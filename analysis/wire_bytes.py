"""wire_bytes.py — 每个 codec 每个 n 的**真实序列化字节数**。

回答 an internal manuscript audit 的 C-04：链路公式用 r（32/192 B）作为每条
记录的字节数，而接收端曲线是用另一个固定布局（38 B 定长记录）测的，JSON 的
真实长度从未记录。本脚本不改任何计时，只把 `microbench_receiver_v2` 里构造
payload 的**同一段代码**拿来量长度，所以量到的是同一批字节。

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
        out["bin_bytes"].append(int(38 * n))       # 定长记录，无消息头
        out["json_per_obj"].append(float(a.mean() / n))
        out["bin_per_obj"].append(38.0)
    return out


def link_load(n_cam: float, n_obj: float, msg_bytes: float) -> float:
    """按**整条消息**计费：N_cam * f * L(n) / R_link。"""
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

    # 在论文用到的四个密度上，把真实长度代进链路公式
    def at(n_obj: float) -> dict:
        # 在实测 knot 上插值 json 长度
        ys = m["json_bytes"]
        L = float(np.interp(n_obj, ns, ys))
        return {
            "n": n_obj,
            "json_msg_bytes": round(L, 1),
            "bin_msg_bytes": round(38 * n_obj, 1),
            "u_link_json_6cam": round(link_load(6, n_obj, L) * 100, 2),
            "u_link_bin_6cam": round(link_load(6, n_obj, 38 * n_obj) * 100, 2),
            "u_link_r32_6cam": round(link_load(6, n_obj, n_obj * (32 + ENVELOPE_B)) * 100, 2),
            "u_link_r192_6cam": round(link_load(6, n_obj, n_obj * (192 + ENVELOPE_B)) * 100, 2),
        }

    densities = [at(x) for x in (6.2, 30.0, 77.0)]

    # W4：12 相机 × 300 对象
    def at_w4(rb: float | None, codec: str) -> float:
        n_obj = 300.0
        if codec == "json":
            L = float(np.interp(n_obj, ns, m["json_bytes"]))
        elif codec == "bin":
            L = 38 * n_obj
        else:
            L = n_obj * (rb + ENVELOPE_B)
        return round(link_load(12, n_obj, L) * 100, 2)

    w4 = {
        "json_actual": at_w4(None, "json"),
        "json_with_envelope": None,
        "bin_actual_38B": at_w4(None, "bin"),
        "bin_with_16B_envelope_54B": None,
        "r32": at_w4(32, "r"),
        "r192": at_w4(192, "r"),
    }
    w4["json_with_envelope"] = round(link_load(12, 300.0, 67617 + 16 * 300) * 100, 2)
    w4["bin_with_16B_envelope_54B"] = round(link_load(12, 300.0, 300 * (38 + ENVELOPE_B)) * 100, 2)
    w4["bin_actual"] = w4["bin_actual_38B"]

    doc = {
        "generated_by": "analysis/wire_bytes.py",
        "source": "microbench_receiver_v2.make_arrays + json_payload (same code path as the timing run)",
        "draws_per_n": DRAWS,
        "binary_record_bytes": 38,
        "envelope_bytes": ENVELOPE_B,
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

    L.append("\n### 把真实长度代进链路公式（6 相机 @30 Hz，100BASE-T1）\n")
    L.append("| n | JSON 消息 B | 二进制消息 B | u_link JSON | u_link 二进制 | u_link r=32B | u_link r=192B |")
    L.append("|---:|---:|---:|---:|---:|---:|---:|")
    for d in densities:
        L.append(f"| {d['n']:g} | {d['json_msg_bytes']:.0f} | {d['bin_msg_bytes']:.0f} | "
                 f"{d['u_link_json_6cam']:.2f}% | {d['u_link_bin_6cam']:.2f}% | "
                 f"{d['u_link_r32_6cam']:.2f}% | {d['u_link_r192_6cam']:.2f}% |")

    L.append("\n### W4（12 相机 × 300 对象 @30 Hz）链路占用\n")
    L.append("| 计费口径 | u_link |\n|---|---:|")
    L.append(f"| JSON 实测长度 | {w4['json_actual']:.2f}% |")
    L.append(f"| 二进制定长 38 B | {w4['bin_actual']:.2f}% |")
    L.append(f"| 模型 r=32 B | {w4['r32']:.2f}% |")
    L.append(f"| 模型 r=192 B | {w4['r192']:.2f}% |")

    with open(os.path.join(OUT, "wire_bytes.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")

    print("\n".join(L))


if __name__ == "__main__":
    main()
