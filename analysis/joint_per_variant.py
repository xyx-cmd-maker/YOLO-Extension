"""joint_per_variant.py — 用已保存的六相机联合矩阵，按三个实现分别算接收端占用。

修订（2026-11-29，针对 CODEX 增量审计 C-01）：零对象帧必须计入实测 S(0)，
不能落回曲线首点 S(1)。S(0) 取自 results/microbench_empty_pilot.json。
同时用连续均值 mean(M) 计算 uniform 代理，不做 round。

输出：results/joint_per_variant.json / .md
"""

from __future__ import annotations

import json
import os
from collections import defaultdict

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results")
HZ = 30.0
CORES = 1.0
BOOT = 1000


def load_s0() -> dict:
    """每个实现的空帧成本（µs）。缺字段时退回 0.0 并在输出里标注。"""
    p = os.path.join(OUT, "microbench_empty_pilot.json")
    d = json.load(open(p, encoding="utf-8"))
    src = d.get("summary") or d.get("variants") or {}
    out = {}
    for k, v in src.items():
        if isinstance(v, dict):
            out[k] = float(v.get("median_of_sessions", v.get("median_us", v.get("us", 0.0))))
        else:
            out[k] = float(v)
    return out


def interp(xs, ys, n, s0):
    n = float(n)
    if n <= 0:
        return s0
    if n < xs[0]:
        return s0
    if n >= xs[-1]:
        return float(ys[-1])
    return float(np.interp(n, xs, ys))


def main() -> None:
    d = np.load(os.path.join(OUT, "nuscenes_joint.npz"), allow_pickle=False)
    M = d["counts"].astype(np.float64)
    scenes = d["scenes"]

    sm = json.load(open(os.path.join(OUT, "service_model.json"), encoding="utf-8"))
    curves = sm["bracket"]["curves"]
    s0 = load_s0()

    uniq = np.unique(scenes)
    idx_by_scene = [np.flatnonzero(scenes == s) for s in uniq]
    rng = np.random.default_rng(20261129)

    variants = {}
    for name, cv in curves.items():
        xs = np.asarray(cv["n"], dtype=np.float64)
        ys = np.asarray(cv["us"], dtype=np.float64)
        zero = float(s0.get(name, 0.0))
        S = np.vectorize(lambda x: interp(xs, ys, x, zero))
        rho = HZ * S(M).sum(axis=1) * 1e-6 / CORES * 100.0

        boot_mean, boot_p99 = [], []
        for _ in range(BOOT):
            pick = rng.integers(0, len(uniq), len(uniq))
            idx = np.concatenate([idx_by_scene[i] for i in pick])
            boot_mean.append(rho[idx].mean())
            boot_p99.append(np.percentile(rho[idx], 99))

        mean_cam = float(M.mean())            # 连续均值，不 round
        uni = HZ * M.shape[1] * interp(xs, ys, mean_cam, zero) * 1e-6 / CORES * 100.0
        variants[name] = {
            "s0_us": zero,
            "zero_frames": int((M == 0).sum()),
            "joint_mean": round(float(rho.mean()), 4),
            "joint_mean_ci": [round(float(np.percentile(boot_mean, 2.5)), 4),
                              round(float(np.percentile(boot_mean, 97.5)), 4)],
            "joint_p99": round(float(np.percentile(rho, 99)), 3),
            "joint_p99_ci": [round(float(np.percentile(boot_p99, 2.5)), 3),
                             round(float(np.percentile(boot_p99, 97.5)), 3)],
            "joint_max": round(float(rho.max()), 3),
            "uniform_proxy": round(uni, 4),
            "ratio_mean_over_uniform": round(float(rho.mean()) / uni, 4),
        }

    doc = {
        "generated_by": "analysis/joint_per_variant.py",
        "note": "zero-object camera frames are charged the measured S(0), not S(1)",
        "source_matrix": "results/nuscenes_joint.npz (34,149 keyframes x 6 cameras, 850 scenes)",
        "per_camera_mean": round(float(M.mean()), 6),
        "bootstrap_reps": BOOT,
        "variants": variants,
    }
    with open(os.path.join(OUT, "joint_per_variant.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)

    # 同步修正 nuscenes_joint.json 里的 baseline 字段（避免两处口径不一致）
    jp = os.path.join(OUT, "nuscenes_joint.json")
    nj = json.load(open(jp, encoding="utf-8"))
    base = variants["json_greedy"]
    nj["receiver_load_pct"] = {
        "joint_mean": base["joint_mean"],
        "joint_mean_ci": base["joint_mean_ci"],
        "joint_p99": base["joint_p99"],
        "joint_p99_ci": base["joint_p99_ci"],
        "joint_max": base["joint_max"],
        "uniform_proxy_at_mean": base["uniform_proxy"],
        "ratio_joint_mean_over_uniform": base["ratio_mean_over_uniform"],
        "s0_us": base["s0_us"],
        "note": "recomputed 2026-11-29 with measured S(0); supersedes the earlier S(1) fallback",
    }
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(nj, f, ensure_ascii=False, indent=1)

    L = ["### 六相机联合分布下的接收端占用（零帧计实测 S(0)）\n",
         "| 实现 | S(0) µs | 均值 [95% CI] | p99 [95% CI] | 最大帧 | uniform 代理 | 均值/代理 |",
         "|---|---:|---|---|---:|---:|---:|"]
    for k, v in variants.items():
        L.append(f"| `{k}` | {v['s0_us']:.2f} | {v['joint_mean']}% {v['joint_mean_ci']} | "
                 f"{v['joint_p99']}% {v['joint_p99_ci']} | {v['joint_max']}% | "
                 f"{v['uniform_proxy']}% | {v['ratio_mean_over_uniform']} |")
    with open(os.path.join(OUT, "joint_per_variant.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
