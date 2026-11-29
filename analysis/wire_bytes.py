"""wire_bytes.py — 每个 codec 每个 n 的**真实序列化字节数**。

回答 an internal manuscript audit 的 C-04：链路公式用 r（32/192 B）作为每条
记录的字节数，而接收端曲线是用另一个固定布局（38 B 定长记录）测的，JSON 的
真实长度从未记录。本脚本不改任何计时，只把 `microbench_receiver_v2` 里构造
payload 的**同一段代码**拿来量长度，所以量到的是同一批字节。

2026-11-29 修订（CODEX C-02 / P0-02）：envelope 必须**对称**计费。
旧表 JSON 行用无 envelope 的 216.4%，二进制行却用含 16 B envelope 的 51.8%，
一边计费一边不计费，且「4.7 倍」正是不对称的产物。现在两种口径都输出：
    * `*_noenv`：只有 codec 自己的字节（原始序列化对比）
    * `*_env`  ：每对象再加 16 B 应用层 envelope（与 §3.1 的链路模型一致，**主口径**）
正文与表格指向 `*_env`。

输出：
    results/wire_bytes.json
    results/wire_bytes.md

用法：python analysis/wire_bytes.py
"""

from __future__ import annotations

import json
import os
import sys

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import microbench_receiver_v2 as mb  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results")

NS = mb.OBJECT_SIZES
DRAWS = 40          # 浮点 repr 长度随取值变化，抽 40 次给均值与极值
HZ = 30.0
CORES = 1.0
ENVELOPE_B = 16
# 100BASE-T1：线速 100 Mbit/s，0.90 有效载荷率
R_LINK = 100e6 / 8 * 0.90


def measure() -> dict:
    out = {"n": [], "json_bytes": [], "json_min": [], "json_max": [],
           "bin_bytes": [], "json_per_obj": [], "bin_per_obj": []}
    for n in NS:
        lens = []
        for s in range(DRAWS):
            rng = np.random.default_rng(1000 + s)
            rec = mb.make_arrays(n, rng)
            lens.append(len(mb.json_payload(rec).encode("utf-8")))
        a = np.asarray(lens)
        out["n"].append(int(n))
        out["json_bytes"].append(float(a.mean()))
        out["json_min"].append(int(a.min()))
        out["json_max"].append(int(a.max()))
        out["bin_bytes"].append(int(38 * n))       # 定长记录
        out["json_per_obj"].append(float(a.mean() / n))
        out["bin_per_obj"].append(38.0)
    return out


def link_load(n_cam: float, n_obj: float, msg_bytes: float) -> float:
    """按**整条消息**计费：N_cam * f * L(n) / R_link。返回小数（未乘 100）。"""
    return n_cam * HZ * msg_bytes / R_LINK


def main() -> None:
    m = measure()
    ns = m["n"]
    rows = []
    for i, n in enumerate(ns):
        rows.append({
            "n": n,
            "json_bytes": round(m["json_bytes"][i], 1),
            "json_range": [m["json_min"][i], m["json_max"][i]],
            "bin_bytes": m["bin_bytes"][i],
            "json_per_obj": round(m["json_per_obj"][i], 2),
        })

    def at(n_obj: float) -> dict:
        """三个密度上把真实长度代进链路公式；两种口径并列输出。"""
        L = float(np.interp(n_obj, ns, m["json_bytes"]))
        L_env = L + ENVELOPE_B * n_obj
        B = 38.0 * n_obj
        B_env = B + ENVELOPE_B * n_obj
        R32 = n_obj * (32 + ENVELOPE_B)
        R192 = n_obj * (192 + ENVELOPE_B)
        ll = lambda msg: link_load(6, n_obj, msg)          # noqa: E731
        return {
            "n": n_obj,
            "json_msg_bytes": round(L, 1),
            "json_msg_bytes_env": round(L_env, 1),
            "bin_msg_bytes": round(B, 1),
            "bin_msg_bytes_env": round(B_env, 1),
            "u_link_json_noenv_6cam": round(ll(L) * 100, 2),
            "u_link_json_env_6cam": round(ll(L_env) * 100, 2),
            "u_link_bin_noenv_6cam": round(ll(B) * 100, 2),
            "u_link_bin_env_6cam": round(ll(B_env) * 100, 2),
            "u_link_r32_6cam": round(ll(R32) * 100, 2),
            "u_link_r192_6cam": round(ll(R192) * 100, 2),
            # 字节比与链路比等价（同 N_cam / f / R_link）
            "ratio_json_env_over_r32": round(L_env / R32, 3),
            "ratio_json_noenv_over_r32": round(L / R32, 3),
            "ratio_bin_env_over_r32": round(B_env / R32, 3),
            "json_per_obj_env": round(L_env / n_obj, 2),
        }

    densities = [at(x) for x in (6.2, 30.0, 77.0)]

    def at_w4() -> dict:
        n_obj = 300.0
        L = float(np.interp(n_obj, ns, m["json_bytes"]))
        L_env = L + ENVELOPE_B * n_obj
        B_env = 38.0 * n_obj + ENVELOPE_B * n_obj
        R32 = n_obj * (32 + ENVELOPE_B)
        R192 = n_obj * (192 + ENVELOPE_B)
        ll = lambda msg: link_load(12, n_obj, msg)         # noqa: E731
        return {
            "n_json_msg_bytes": round(L, 1),
            "json_noenv": round(ll(L) * 100, 2),
            "json_env": round(ll(L_env) * 100, 2),
            "bin_noenv_38B": round(ll(38.0 * n_obj) * 100, 2),
            "bin_env_54B": round(ll(B_env) * 100, 2),
            "r32": round(ll(R32) * 100, 2),
            "r192": round(ll(R192) * 100, 2),
            "ratio_json_env_over_r32": round(L_env / R32, 3),
            "ratio_json_noenv_over_r32": round(L / R32, 3),
            "ratio_bin_env_over_r32": round(B_env / R32, 3),
        }

    w4 = at_w4()

    doc = {
        "generated_by": "analysis/wire_bytes.py",
        "source": "microbench_receiver_v2.make_arrays + json_payload (same code path as the timing run)",
        "draws_per_n": DRAWS,
        "binary_record_bytes": 38,
        "envelope_bytes": ENVELOPE_B,
        "primary_protocol": ("every codec charged ENVELOPE_B per record (u_link_*_env); "
                             "the *_noenv fields are the codec-only comparison and are NOT "
                             "the paper's primary accounting"),
        "link": "100BASE-T1, 0.90 effective payload rate = 11.25 MB/s",
        "per_n": rows,
        "observed_density_link_load_pct_6cam": densities,
        "w4_link_load_pct_12cam": w4,
    }

    with open(os.path.join(OUT, "wire_bytes.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)

    L = ["### 真实序列化字节（同一构造代码，40 次抽样）\n",
         "| n | JSON 消息字节（均值） | 范围 | 二进制消息字节 | JSON B/对象 |",
         "|---:|---:|---|---:|---:|"]
    for r in rows:
        L.append(f"| {r['n']} | {r['json_bytes']:.0f} | {r['json_range'][0]}-{r['json_range'][1]} | "
                 f"{r['bin_bytes']} | {r['json_per_obj']:.1f} |")

    L.append("\n### 对称口径（每个 codec 都加 16 B envelope；**主口径**）\n")
    L.append("| n | JSON 消息 B | u_link JSON | u_link 二进制 | u_link r=32B | u_link r=192B | JSON/r32 |")
    L.append("|---:|---:|---:|---:|---:|---:|---:|")
    for d in densities:
        L.append(f"| {d['n']:g} | {d['json_msg_bytes_env']:.0f} | {d['u_link_json_env_6cam']:.2f}% | "
                 f"{d['u_link_bin_env_6cam']:.2f}% | {d['u_link_r32_6cam']:.2f}% | "
                 f"{d['u_link_r192_6cam']:.2f}% | {d['ratio_json_env_over_r32']:.2f}x |")

    L.append("\n### 不对称口径（仅 codec 字节，供对照；不代表链路模型）\n")
    L.append("| n | u_link JSON | u_link 二进制 | u_link r=32B | JSON/r32 |")
    L.append("|---:|---:|---:|---:|---:|")
    for d in densities:
        L.append(f"| {d['n']:g} | {d['u_link_json_noenv_6cam']:.2f}% | "
                 f"{d['u_link_bin_noenv_6cam']:.2f}% | {d['u_link_r32_6cam']:.2f}% | "
                 f"{d['ratio_json_noenv_over_r32']:.2f}x |")

    L.append("\n### W4（12 相机 × 300 对象 @30 Hz）链路占用\n")
    L.append("| 计费口径 | u_link | 相对 r=32B |\n|---|---:|---:|")
    L.append(f"| JSON，含 envelope（主口径） | {w4['json_env']:.2f}% | {w4['ratio_json_env_over_r32']:.2f}x |")
    L.append(f"| JSON，仅 codec | {w4['json_noenv']:.2f}% | {w4['ratio_json_noenv_over_r32']:.2f}x |")
    L.append(f"| 二进制 54 B（38+16） | {w4['bin_env_54B']:.2f}% | {w4['ratio_bin_env_over_r32']:.2f}x |")
    L.append(f"| 二进制 38 B（仅 codec） | {w4['bin_noenv_38B']:.2f}% | — |")
    L.append(f"| 模型 r=32 B（+16） | {w4['r32']:.2f}% | 1.00x |")
    L.append(f"| 模型 r=192 B（+16） | {w4['r192']:.2f}% | — |")

    with open(os.path.join(OUT, "wire_bytes.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")

    print("\n".join(L))


if __name__ == "__main__":
    main()
