"""seed_sweep.py — q=173/174/175 与多 seed 的事件仿真。

回答 an internal manuscript audit 的 C-06：`q*=174` 是按 S(q*)=budget 反解出的
**边界**，而原截断扫描只跑了 16/32/64/100/150/200/300，从没在 174 附近跑过，
也只有一个 seed（12345）。本脚本在边界两侧各跑一点，并对每个点跑 20 个 seed，
给出 miss rate 的跨 seed 区间。

输出：results/seed_sweep.json / results/seed_sweep.md
用法：python analysis/seed_sweep.py
"""

from __future__ import annotations

import json
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gateway_sim as gs  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results")

SEEDS = list(range(1, 21))
CAPS = (150, 173, 174, 175, 200, 300)
CASES = [("W4 12x300 @30Hz", 32), ("W4 12x300 @30Hz", 192)]


def run_case(wname: str, rb: int) -> list:
    gs.load_service_curve()
    n_cam, n_obj, hz = gs.WORKLOADS[wname]
    rows = []
    for q in CAPS:
        recs = []
        for s in SEEDS:
            r = gs.run(n_cam, n_obj, hz, rb, gs.LINKS["100BASE-T1"],
                       gs.PHASES["staggered"], seed=s, obj_cap=q)
            if r is None:
                continue
            recs.append(r)
        if not recs:
            continue
        miss = [r["deadline_miss_frac"] * 100 for r in recs]
        util = [r["recv_util"] * 100 for r in recs]
        p99 = [r["lat_p99_ms"] for r in recs]
        rows.append({
            "workload": wname, "record_bytes": rb, "cap": q,
            "seeds": len(recs),
            "recv_util_mean": round(st.mean(util), 2),
            "recv_util_min": round(min(util), 2),
            "recv_util_max": round(max(util), 2),
            "miss_mean": round(st.mean(miss), 2),
            "miss_min": round(min(miss), 2),
            "miss_max": round(max(miss), 2),
            "seeds_with_miss": sum(1 for m in miss if m > 0),
            "p99_mean_ms": round(st.mean(p99), 1),
            "p99_min_ms": round(min(p99), 1),
            "p99_max_ms": round(max(p99), 1),
        })
    return rows


def main() -> None:
    out = {"generated_by": "analysis/seed_sweep.py", "seeds": SEEDS,
           "phase": "staggered", "link": "100BASE-T1", "rows": []}
    for wname, rb in CASES:
        out["rows"].extend(run_case(wname, rb))

    with open(os.path.join(OUT, "seed_sweep.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    L = ["### 截断上限 q 附近与多 seed（相位错开，100BASE-T1）\n",
         "| workload | rec | q | seeds | 接收端占用 均值[min,max] | 超时率 均值[min,max] | 有超时的 seed | p99 ms 均值[min,max] |",
         "|---|---:|---:|---:|---|---|---|---|"]
    for r in out["rows"]:
        L.append(f"| {r['workload']} | {r['record_bytes']} B | {r['cap']} | {r['seeds']} | "
                 f"{r['recv_util_mean']:.1f}% [{r['recv_util_min']:.1f}, {r['recv_util_max']:.1f}] | "
                 f"{r['miss_mean']:.2f}% [{r['miss_min']:.2f}, {r['miss_max']:.2f}] | "
                 f"{r['seeds_with_miss']}/{r['seeds']} | "
                 f"{r['p99_mean_ms']:.0f} [{r['p99_min_ms']:.0f}, {r['p99_max_ms']:.0f}] |")

    with open(os.path.join(OUT, "seed_sweep.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
