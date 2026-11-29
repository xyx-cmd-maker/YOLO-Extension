"""fit_service_model.py — 把微基准实测数据整理成接收端服务时间模型。

不做参数化硬套，**直接输出实测曲线**供插值：
    S(n) = interp(n; 实测点)         [微秒]

两个入口：
    v1：results/microbench_local.json         单个实现、单会话、未绑核（历史）
    v2：results/microbench_v2.json            三实现、3 会话、已绑核（当前主口径）

v2 时 `curve_n/curve_us` 取主变体 json_greedy，其余两个实现写入 `bracket`，
供 capacity_map 生成"实现区间"表（E7/E5 的落点）。

输出： results/service_model.json

用法：
    python analysis/fit_service_model.py                                  # 自动：有 v2 用 v2
    python analysis/fit_service_model.py --in results/microbench_local.json  # 强制 v1
    python analysis/fit_service_model.py --variant bin_grid               # 换主变体
"""

from __future__ import annotations

import glob
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
PRIMARY = "json_greedy"


def r2(y, yhat) -> float:
    ss_res = ((y - yhat) ** 2).sum()
    ss_tot = ((y - y.mean()) ** 2).sum()
    return float(1.0 - ss_res / ss_tot) if ss_tot > 0 else 1.0


def summarise(n, t):
    """线性拟合（真实密度区间 n<=32）+ n>=32 的幂律指数 + 摊薄成本。"""
    m = n <= 32
    c1, c0 = np.polyfit(n[m], t[m], 1)
    lin = {"a_us": float(c0), "c_us_per_obj": float(c1),
           "r2": r2(t[m], np.polyval([c1, c0], n[m])), "n_points": int(m.sum())}
    m2 = n >= 32
    k = float(np.polyfit(np.log(n[m2]), np.log(t[m2]), 1)[0])
    per = {int(ni): float(ti / ni) for ni, ti in zip(n, t)}
    best = min(per.items(), key=lambda kv: kv[1])
    return lin, k, per, {"n": best[0], "us_per_object": best[1]}


def load_v1(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    rows = sorted(d["rows"], key=lambda r: r["n_objects"])
    n = np.array([r["n_objects"] for r in rows], dtype=np.float64)
    t = np.array([r["total_us_median"] for r in rows], dtype=np.float64)
    return d["info"], n, t, None


def load_v2(path):
    """返回 {variant: (n, t)}；每 n 取**跨 session 中位数**（不是把 3 份样本混在一起）。

    优先用 JSON 里已经算好的 agg（正是"3 session 中位数"），缺失时回落到行内中位数。
    """
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    variants = sorted({r["variant"] for r in d["rows"]})
    agg = d.get("agg", {})
    out = {}
    for v in variants:
        if f"{v}|1" in agg:
            ns = sorted(int(k.split("|")[1]) for k in agg if k.startswith(v + "|"))
            n = np.array(ns, dtype=np.float64)
            t = np.array([agg[f"{v}|{x}"]["median_us"] for x in ns], dtype=np.float64)
        else:
            rows = sorted([r for r in d["rows"] if r["variant"] == v], key=lambda r: r["n"])
            n = np.array([r["n"] for r in rows], dtype=np.float64)
            t = np.array([r["median_us"] for r in rows], dtype=np.float64)
        out[v] = (n, t)
    return d["info"], out


def main() -> None:
    forced = sys.argv[sys.argv.index("--in") + 1] if "--in" in sys.argv else None
    variant = sys.argv[sys.argv.index("--variant") + 1] if "--variant" in sys.argv else PRIMARY

    v2_path = os.path.join(RES, "microbench_v2.json")
    use_v2 = (forced is None) and os.path.exists(v2_path)
    if forced:
        use_v2 = os.path.basename(forced).startswith("microbench_v2")

    if use_v2:
        path = forced or v2_path
        info, curves = load_v2(path)
        if variant not in curves:
            variant = sorted(curves)[0]
        n, t = curves[variant]
        lin, k, per, best = summarise(n, t)

        bracket = {"variants": list(curves), "curves": {}, "linear_le32": {},
                   "exponent_ge32": {}, "spread_at_n": {}}
        for v, (nv, tv) in curves.items():
            lg, kg, _, _ = summarise(nv, tv)
            bracket["curves"][v] = {"n": nv.tolist(), "us": tv.tolist()}
            bracket["linear_le32"][v] = lg
            bracket["exponent_ge32"][v] = kg
        common_n = sorted(set(curves[list(curves)[0]][0].tolist()))
        for nn in common_n:
            vals = []
            for v in curves:
                nv, tv = curves[v]
                vals.append(float(np.interp(nn, nv, tv)))
            bracket["spread_at_n"][str(int(nn))] = {
                "min_us": min(vals), "max_us": max(vals),
                "ratio": (max(vals) / min(vals)) if min(vals) > 0 else float("inf")}

        out = {
            "source": os.path.relpath(path, ROOT),
            "host": info,
            "primary_variant": variant,
            "model": "empirical piecewise-linear interpolation of measured S(n)",
            "protocol": {"sessions": info.get("sessions"),
                         "reps": info.get("reps"),
                         "pinned": info.get("pinned"),
                         "order": "shuffled per session",
                         "record_bytes_binary": info.get("record_bytes_binary")},
            "curve_n": n.tolist(),
            "curve_us": t.tolist(),
            "linear_le32": lin,
            "exponent_ge32": k,
            "us_per_object_by_n": per,
            "best_per_object": {"n": best["n"], "us_per_object": best["us_per_object"]},
            "bracket": bracket,
        }
    else:
        path = forced or os.path.join(RES, "microbench_local.json")
        if not os.path.exists(path):
            cands = sorted(glob.glob(os.path.join(RES, "microbench_*.json")))
            path = cands[0] if cands else path
        info, n, t, _ = load_v1(path)
        lin, k, per, best = summarise(n, t)
        out = {
            "source": os.path.relpath(path, ROOT),
            "host": info,
            "primary_variant": "single",
            "model": "empirical piecewise-linear interpolation of measured S(n)",
            "protocol": {"sessions": 1, "reps": info.get("reps"),
                         "pinned": False, "order": "ascending n", "record_bytes_binary": None},
            "curve_n": n.tolist(),
            "curve_us": t.tolist(),
            "linear_le32": lin,
            "exponent_ge32": k,
            "us_per_object_by_n": per,
            "best_per_object": {"n": best["n"], "us_per_object": best["us_per_object"]},
        }

    with open(os.path.join(RES, "service_model.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    print(f"source         : {out['source']}  (primary = {out['primary_variant']})")
    print(f"protocol       : {out['protocol']}")
    print(f"linear n<=32   : S(n) = {out['linear_le32']['a_us']:.2f} + "
          f"{out['linear_le32']['c_us_per_obj']:.2f}*n  "
          f"(R^2={out['linear_le32']['r2']:.4f}, {out['linear_le32']['n_points']} pts)")
    print(f"exponent n>=32 : total ~ n^{out['exponent_ge32']:.2f}")
    print("us/object      : " + ", ".join(f"n={k2}:{v:.2f}"
                                          for k2, v in out["us_per_object_by_n"].items()))
    b = out.get("bracket")
    if b:
        print(f"bracket        : {', '.join(b['variants'])}")
        print("  exponent     : " + ", ".join(f"{v}={x:.2f}"
                                              for v, x in b["exponent_ge32"].items()))
        print("  spread ratio : " + ", ".join(f"n={k2}:{v['ratio']:.2f}x"
                                              for k2, v in b["spread_at_n"].items()))


if __name__ == "__main__":
    main()
