"""arm_vs_amd64.py — 两台主机的服务曲线逐点比对。

输入：results/microbench_v2.json（AMD64，论文现用）
      results/arm_microbench_v2.json（ARM64，Neoverse-N2 云端实例）
输出：results/arm_vs_amd64.json / .md

判据事先声明：三实现在每个 n 上的**排序**是否保持；ARM/AMD 比值是否落在 0.5-2.0。
"""

from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")

VARS = ["json_greedy", "bin_greedy", "bin_grid"]


def load(name: str) -> dict:
    with open(os.path.join(RES, name), encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    amd = load("microbench_v2.json")
    arm = load("arm_microbench_v2.json")
    ns = sorted({int(k.split("|")[1]) for k in amd["agg"]})

    rows, ratios, order_ok = [], [], 0
    for n in ns:
        a = {v: amd["agg"][f"{v}|{n}"]["median_us"] for v in VARS}
        b = {v: arm["agg"][f"{v}|{n}"]["median_us"] for v in VARS}
        r = {v: b[v] / a[v] for v in VARS}
        ra = sorted(VARS, key=lambda v: a[v])
        rb = sorted(VARS, key=lambda v: b[v])
        same = ra == rb
        order_ok += int(same)
        ratios.extend(r.values())
        rows.append({
            "n": n,
            "amd": {v: round(a[v], 2) for v in VARS},
            "arm": {v: round(b[v], 2) for v in VARS},
            "ratio": {v: round(r[v], 3) for v in VARS},
            "order_amd": ra, "order_arm": rb, "order_preserved": same,
            "spread_amd_pct": {v: round(amd["agg"][f"{v}|{n}"].get("spread_pct", 0.0), 2) for v in VARS},
            "spread_arm_pct": {v: round(arm["agg"][f"{v}|{n}"].get("spread_pct", 0.0), 2) for v in VARS},
        })

    doc = {
        "generated_by": "analysis/arm_vs_amd64.py",
        "hosts": {"amd64": amd["info"], "arm64": arm["info"]},
        "points": len(ns) * len(VARS),
        "ratio_min": round(min(ratios), 3),
        "ratio_max": round(max(ratios), 3),
        "order_preserved_at_n": f"{order_ok}/{len(ns)}",
        "criteria": {
            "ordering": "identical rank of the three variants at every measured n",
            "ratio_band": [0.5, 2.0],
            "ordering_met": order_ok == len(ns),
            "ratio_met": 0.5 <= min(ratios) and max(ratios) <= 2.0,
        },
        "rows": rows,
    }
    with open(os.path.join(RES, "arm_vs_amd64.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)

    L = ["### ARM64 与 AMD64 的逐点比对（同一脚本、同一协议、同样的 numpy 2.5.2）\n",
         f"- 机器：AMD64 = {amd['info']['processor']}（{amd['info']['cpu_count']} 逻辑核，Python {amd['info']['python']}）；"
         f"ARM64 = Neoverse-N2（4 vCPU @3.0 GHz，Python {arm['info']['python']}）",
         f"- 每机 3 session × 800 reps × 50 warm-up，中位数；ARM 侧 `--cool 15`，`pinned={arm['info']['pinned']}`",
         f"- 排序保持：**{doc['order_preserved_at_n']}** 个 n；比值范围 **{doc['ratio_min']}–{doc['ratio_max']}×**",
         "",
         "| n | json AMD | json ARM | 比 | greedy AMD | greedy ARM | 比 | grid AMD | grid ARM | 比 |",
         "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        L.append(f"| {r['n']} | {r['amd']['json_greedy']:.1f} | {r['arm']['json_greedy']:.1f} | "
                 f"{r['ratio']['json_greedy']:.2f} | {r['amd']['bin_greedy']:.1f} | {r['arm']['bin_greedy']:.1f} | "
                 f"{r['ratio']['bin_greedy']:.2f} | {r['amd']['bin_grid']:.1f} | {r['arm']['bin_grid']:.1f} | "
                 f"{r['ratio']['bin_grid']:.2f} |")
    with open(os.path.join(RES, "arm_vs_amd64.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))
    print()
    print("order preserved:", doc["order_preserved_at_n"])
    print("ratios:", doc["ratio_min"], "-", doc["ratio_max"])


if __name__ == "__main__":
    main()
