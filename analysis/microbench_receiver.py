"""microbench_receiver.py — 测接收端「每对象服务成本 c」与「每条消息固定成本 a」。

测的是什么（可复现的最小接收端流水线）：
    1) deserialize : 一条 JSON object-list message -> 结构化记录
    2) associate   : 检测框与已有 track 的贪心最近邻关联
    3) update      : alpha-beta 跟踪器更新 / 新建 / 滑行

这不是量产融合栈，是**同一个算法在目标机器上的成本下界**。论文里必须这样写。

用法：
    python analysis/microbench_receiver.py                 # 终端表格
    python analysis/microbench_receiver.py --json out.json # 另存 JSON（贴回给 the author 用这个）
    python analysis/microbench_receiver.py --reps 2000

无第三方依赖（只用 numpy，若缺失则退化为纯 Python）。
"""

from __future__ import annotations

import json
import os
import platform
import statistics
import sys
import time

try:
    import numpy as np
except Exception:                                   # pragma: no cover
    np = None

OBJECT_SIZES = (1, 4, 8, 16, 32, 64, 128, 300)
WARMUP = 50


# ----------------------------------------------------------------- 数据构造
def make_message(n: int, rng):
    """构造一条 object-list message（n 条记录，字段按 ISO 23150 风格的精简子集）。"""
    recs = []
    for i in range(n):
        recs.append({
            "id": i,
            "x": rng.uniform(-50, 50),
            "y": rng.uniform(-20, 20),
            "vx": rng.uniform(-15, 15),
            "vy": rng.uniform(-5, 5),
            "w": rng.uniform(1.5, 2.5),
            "h": rng.uniform(1.4, 2.0),
            "cls": i % 5,
            "conf": rng.random(),
            "age": i % 7,
            "status": i % 3,
        })
    return json.dumps({"cam": 0, "ts": 123456789, "n": n, "objects": recs})


# ----------------------------------------------------------------- 三代流水线
def deserialize(payload: str):
    return json.loads(payload)["objects"]


def associate(tracks, dets):
    """贪心最近邻：先在代价矩阵里按距离升序配对。返回 (matches, unmatched_dets)。"""
    if not tracks or not dets:
        return [], list(range(len(dets)))
    if np is not None:
        t = np.asarray([(tr[0], tr[1]) for tr in tracks], dtype=np.float64)
        d = np.asarray([(de["x"], de["y"]) for de in dets], dtype=np.float64)
        cost = ((t[:, None, :] - d[None, :, :]) ** 2).sum(-1)
        order = np.argsort(cost, axis=None)
        used_t = set()
        used_d = set()
        matches = []
        for flat in order:
            ti, di = divmod(int(flat), cost.shape[1])
            if ti in used_t or di in used_d:
                continue
            if cost[ti, di] > 25.0:          # 5 m 门限
                break
            used_t.add(ti)
            used_d.add(di)
            matches.append((ti, di))
        return matches, [i for i in range(len(dets)) if i not in used_d]
    # 纯 Python 退化路径
    pairs = []
    for ti, tr in enumerate(tracks):
        for di, de in enumerate(dets):
            pairs.append((((tr[0] - de["x"]) ** 2 + (tr[1] - de["y"]) ** 2), ti, di))
    pairs.sort()
    used_t, used_d, matches = set(), set(), []
    for dist, ti, di in pairs:
        if dist > 25.0:
            break
        if ti in used_t or di in used_d:
            continue
        used_t.add(ti)
        used_d.add(di)
        matches.append((ti, di))
    return matches, [i for i in range(len(dets)) if i not in used_d]


def update(tracks, dets, matches, unmatched, alpha=0.6, beta=0.2):
    """alpha-beta 更新；新目标建 track；未匹配 track 滑行。"""
    for ti, di in matches:
        tr = tracks[ti]
        de = dets[di]
        rx = de["x"] - tr[0]
        ry = de["y"] - tr[1]
        tr[0] += alpha * rx
        tr[1] += alpha * ry
        tr[2] += beta * rx
        tr[3] += beta * ry
    for di in unmatched:
        de = dets[di]
        tracks.append([de["x"], de["y"], de["vx"], de["vy"], 1])
    return tracks


# ----------------------------------------------------------------- 计时
def bench(n: int, reps: int, seed: int = 0) -> dict:
    import random
    rng = random.Random(seed)
    payload = make_message(n, rng)

    # 预热 + 预算好 tracks（模拟稳态：track 数与检测数同量级）
    tracks = [[rng.uniform(-50, 50), rng.uniform(-20, 20), 0.0, 0.0, 1] for _ in range(n)]
    for _ in range(WARMUP):
        dets = deserialize(payload)
        m, u = associate(tracks, dets)
        tracks = update(tracks, dets, m, u)
        tracks = tracks[:n]

    t_deser, t_assoc, t_upd, t_tot = [], [], [], []
    for _ in range(reps):
        # deserialize
        t0 = time.perf_counter_ns()
        dets = deserialize(payload)
        t1 = time.perf_counter_ns()
        # associate
        m, u = associate(tracks, dets)
        t2 = time.perf_counter_ns()
        # update
        tracks = update(tracks, dets, m, u)
        tracks = tracks[:n]
        t3 = time.perf_counter_ns()
        t_deser.append(t1 - t0)
        t_assoc.append(t2 - t1)
        t_upd.append(t3 - t2)
        t_tot.append(t3 - t0)

    med = lambda xs: statistics.median(xs) / 1000.0      # ns -> us
    p99 = lambda xs: sorted(xs)[int(0.99 * (len(xs) - 1))] / 1000.0
    return {
        "n_objects": n,
        "total_us_median": med(t_tot),
        "total_us_p99": p99(t_tot),
        "deserialize_us": med(t_deser),
        "associate_us": med(t_assoc),
        "update_us": med(t_upd),
        "us_per_object": med(t_tot) / n,
    }


def fit(rows, nmax=None) -> dict:
    """最小二乘拟合 total(n) = a + c*n（可限定在真实密度区间）。"""
    sel = [r for r in rows if (nmax is None or r["n_objects"] <= nmax)]
    xs = [r["n_objects"] for r in sel]
    ys = [r["total_us_median"] for r in sel]
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    c = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
    a = my - c * mx
    return {"a_us": a, "c_us_per_object": c, "n_points": n}


def loglog_slope(rows) -> float:
    """总成本对 n 的幂律指数：>1 表示超线性。"""
    import math
    xs = [math.log(r["n_objects"]) for r in rows if r["n_objects"] >= 4]
    ys = [math.log(r["total_us_median"]) for r in rows if r["n_objects"] >= 4]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0


def main() -> None:
    reps = 500
    if "--reps" in sys.argv:
        reps = int(sys.argv[sys.argv.index("--reps") + 1])

    info = {
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "numpy": (np.__version__ if np is not None else None),
        "reps": reps,
    }
    rows = [bench(n, reps) for n in OBJECT_SIZES]
    fit_all = fit(rows)
    fit_real = fit(rows, nmax=32)          # 真实密度区间（nuScenes p99 = 30）
    slope = loglog_slope(rows)
    out = {"info": info, "rows": rows,
           "fit_all": fit_all, "fit_realistic_nmax32": fit_real,
           "loglog_slope": slope}

    print(f"### 接收端微基准  ({info['machine']}, {info['cpu_count']} cores, "
          f"py{info['python']}, reps={reps})\n")
    print("| n_objects | total_us(med) | total_us(p99) | deserialize | associate | update | us/object |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['n_objects']} | {r['total_us_median']:.1f} | {r['total_us_p99']:.1f} | "
              f"{r['deserialize_us']:.1f} | {r['associate_us']:.1f} | "
              f"{r['update_us']:.1f} | {r['us_per_object']:.2f} |")
    print(f"\n拟合（全区间 1–300）： a = {fit_all['a_us']:.1f} us/message, "
          f"c = {fit_all['c_us_per_object']:.2f} us/object")
    print(f"拟合（真实密度 n≤32）： a = {fit_real['a_us']:.1f} us/message, "
          f"c = {fit_real['c_us_per_object']:.2f} us/object")
    print(f"幂律指数（total ∝ n^k）： k = {slope:.2f}  "
          f"（k>1 表示超线性，线性成本模型在高密度下会低估）")

    if "--json" in sys.argv:
        p = sys.argv[sys.argv.index("--json") + 1]
        with open(p, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
        print(f"\nwrote {p}")


if __name__ == "__main__":
    main()
