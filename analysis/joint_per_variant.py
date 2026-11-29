"""joint_per_variant.py — 用已保存的六相机联合矩阵，按三个实现分别算接收端占用。

`nuscenes_joint.py` 只用了 baseline 曲线；这里读 `results/nuscenes_joint.npz`
（34,149 x 6 计数矩阵 + scene 标识）和 `results/service_model.json` 的
`bracket.curves`，对每个实现算：

  * 每帧联合接收端占用 rho_i = f * sum_k S_variant(n_ik) / C
  * mean / p99 / max，以及按 scene 聚类的 bootstrap 95% CI
  * 与 uniform 代理（N_cam * S_variant(mean)）的比值

输出：results/joint_per_variant.json / .md
用法：python analysis/joint_per_variant.py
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


def interp(xs, ys, n):
    n = float(n)
    if n <= xs[0]:
        return float(ys[0])
    if n >= xs[-1]:
        return float(ys[-1])
    return float(np.interp(n, xs, ys))


def main() -> None:
    d = np.load(os.path.join(OUT, "nuscenes_joint.npz"), allow_pickle=False)
    M = d["counts"].astype(np.float64)          # (34149, 6)
    scenes = d["scenes"]

    sm = json.load(open(os.path.join(OUT, "service_model.json"), encoding="utf-8"))
    curves = sm["bracket"]["curves"]

    uniq = np.unique(scenes)
    idx_by_scene = [np.flatnonzero(scenes == s) for s in uniq]
    rng = np.random.default_rng(20261129)

    variants = {}
    for name, cv in curves.items():
        xs = np.asarray(cv["n"], dtype=np.float64)
        ys = np.asarray(cv["us"], dtype=np.float64)
        S = np.vectorize(lambda x: interp(xs, ys, x))
        rho = HZ * S(M).sum(axis=1) * 1e-6 / CORES * 100.0

        boot_mean, boot_p99 = [], []
        for _ in range(BOOT):
            pick = rng.integers(0, len(uniq), len(uniq))
            idx = np.concatenate([idx_by_scene[i] for i in pick])
            boot_mean.append(rho[idx].mean())
            boot_p99.append(np.percentile(rho[idx], 99))

        mean_cam = float(M.mean())
        uni = HZ * M.shape[1] * interp(xs, ys, round(mean_cam)) * 1e-6 / CORES * 100.0
        variants[name] = {
            "joint_mean": round(float(rho.mean()), 3),
            "joint_mean_ci": [round(float(np.percentile(boot_mean, 2.5)), 3),
                              round(float(np.percentile(boot_mean, 97.5)), 3)],
            "joint_p99": round(float(np.percentile(rho, 99)), 3),
            "joint_p99_ci": [round(float(np.percentile(boot_p99, 2.5)), 3),
                             round(float(np.percentile(boot_p99, 97.5)), 3)],
            "joint_max": round(float(rho.max()), 3),
            "uniform_proxy": round(uni, 3),
            "ratio_mean_over_uniform": round(float(rho.mean()) / uni, 4),
            "pct_of_frames_above_1pc": round(float((rho > 1.0).mean() * 100), 3),
        }

    doc = {
        "generated_by": "analysis/joint_per_variant.py",
        "source_matrix": "results/nuscenes_joint.npz (34,149 keyframes x 6 cameras, 850 scenes)",
        "bootstrap_reps": BOOT,
        "variants": variants,
    }
    with open(os.path.join(OUT, "joint_per_variant.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)

    L = ["### 六相机联合分布下的接收端占用（真联合，非 uniform 代理）\n",
         "| 实现 | 均值 [95% CI] | p99 [95% CI] | 最大帧 | uniform 代理 | 均值/代理 | 超 1% 的帧 |",
         "|---|---|---|---:|---:|---:|---:|"]
    for k, v in variants.items():
        L.append(f"| `{k}` | {v['joint_mean']}% {v['joint_mean_ci']} | {v['joint_p99']}% {v['joint_p99_ci']} | "
                 f"{v['joint_max']}% | {v['uniform_proxy']}% | {v['ratio_mean_over_uniform']} | "
                 f"{v['pct_of_frames_above_1pc']}% |")
    with open(os.path.join(OUT, "joint_per_variant.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
