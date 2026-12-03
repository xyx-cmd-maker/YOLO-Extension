"""microbench_receiver_v2.py — 接收端成本的**实现区间**（P0-E1）。

动机（2026-11-29 审计 E7）：
    旧版只测了 JSON + 全对全贪心 + Python 循环。审计发现真实密度区间 66%
    的成本是 JSON 解析、n=300 时 80% 是纯 Python 的 n^2 循环，所以"下界"
    这个说法不成立。本脚本用三个实现把 S(n) 括成区间：

        json_greedy  JSON 解码 + 全对全贪心      （= 旧版基线的同构复现）
        bin_greedy   定长二进制解码 + 全对全贪心  （只换 codec）
        bin_grid     定长二进制解码 + 5m 网格哈希 （再换关联）

    公平性设计：三者共用**同一份**关联代码与**同一份**更新代码（Python list
    轨道存储），差异只在 (a) 解码路径 (b) 关联数据结构。因此
    bin_greedy/json_greedy 隔离 codec 效应，bin_grid/bin_greedy 隔离关联效应。

    三者都是"贪心最近邻 + 5 m 门限 + alpha-beta"，**不是**同等质量的关联器
    （网格版按检测顺序贪心，基线按全局代价升序贪心），所以只用它括**成本**，
    不用它比精度。

协议（针对审计 §3.2 十条）：
    * 每个 (variant, n) 跑 reps 次，报 median 与 p99，并跨 sessions 报离散
    * 尺寸顺序按 seed 打乱（消除"升序测量 × 热状态"混杂）
    * Windows 下绑核 + HIGH_PRIORITY_CLASS（--no-pin 可关闭，便于对照）
    * session 之间插入冷却

用法：
    python analysis/microbench_receiver_v2.py --pilot                  # 1 session / 200 reps
    python analysis/microbench_receiver_v2.py --sessions 3 --reps 800  # 正式
    python analysis/microbench_receiver_v2.py --json results/microbench_v2.json
"""

from __future__ import annotations

import json
import os
import platform
import random
import statistics
import sys
import time

import numpy as np

OBJECT_SIZES = (1, 4, 8, 16, 32, 64, 128, 300)
WARMUP = 50
CELL = 5.0
GATE2 = CELL * CELL

# 定长记录：38 B，字段与 JSON 版一一对应
DT = np.dtype([
    ("id", "<i4"), ("x", "<f4"), ("y", "<f4"), ("vx", "<f4"), ("vy", "<f4"),
    ("w", "<f4"), ("h", "<f4"), ("cls", "<i2"), ("conf", "<f4"),
    ("age", "<i2"), ("status", "<i2"),
])
assert DT.itemsize == 38, DT.itemsize


# ---------------------------------------------------------------- 负载构造
def make_arrays(n, rng):
    rec = np.zeros(n, dtype=DT)
    rec["id"] = np.arange(n)
    rec["x"] = rng.uniform(-50, 50, n)
    rec["y"] = rng.uniform(-20, 20, n)
    rec["vx"] = rng.uniform(-15, 15, n)
    rec["vy"] = rng.uniform(-5, 5, n)
    rec["w"] = rng.uniform(1.5, 2.5, n)
    rec["h"] = rng.uniform(1.4, 2.0, n)
    rec["cls"] = np.arange(n) % 5
    rec["conf"] = rng.random(n)
    rec["age"] = np.arange(n) % 7
    rec["status"] = np.arange(n) % 3
    return rec


def json_payload(rec):
    objs = [{"id": int(r["id"]), "x": float(r["x"]), "y": float(r["y"]),
             "vx": float(r["vx"]), "vy": float(r["vy"]), "w": float(r["w"]),
             "h": float(r["h"]), "cls": int(r["cls"]), "conf": float(r["conf"]),
             "age": int(r["age"]), "status": int(r["status"])} for r in rec]
    return json.dumps({"cam": 0, "ts": 123456789, "n": len(rec), "objects": objs})


# ---------------------------------------------------------------- 解码（唯一的差异之一）
def decode_json(payload):
    """JSON -> [(x, y, vx, vy), ...]：含 dict 访问与元组化，是 JSON 路线的真实成本。"""
    objs = json.loads(payload)["objects"]
    return [(o["x"], o["y"], o["vx"], o["vy"]) for o in objs]


def decode_bin(payload):
    """定长二进制 -> [(x, y, vx, vy), ...]：frombuffer + 列取址 + zip。"""
    a = np.frombuffer(payload, dtype=DT)
    return list(zip(a["x"].tolist(), a["y"].tolist(),
                    a["vx"].tolist(), a["vy"].tolist()))


# ---------------------------------------------------------------- 关联（唯一的差异之二）
def assoc_greedy(tracks, recs):
    """基线：全对全代价矩阵 + 全局升序贪心（与 microbench_receiver.py 同构）。

    tracks = [[x,y,vx,vy,1], ...]；recs = [(x,y,vx,vy), ...]
    代价矩阵与 argsort 交给 numpy，候选遍历仍是 Python 层 —— 这就是旧版
    n=300 时占 80% 成本的那个 n^2 循环，必须原样保留才能做锚点对比。
    """
    nd = len(recs)
    if not tracks or nd == 0:
        return [], list(range(nd))
    t = np.asarray([(tr[0], tr[1]) for tr in tracks], dtype=np.float64)
    d = np.asarray([(r[0], r[1]) for r in recs], dtype=np.float64)
    cost = ((t[:, None, :] - d[None, :, :]) ** 2).sum(-1)
    order = np.argsort(cost, axis=None)
    used_t, used_d, matches = set(), set(), []
    for flat in order:
        ti, di = divmod(int(flat), nd)
        if ti in used_t or di in used_d:
            continue
        if cost[ti, di] > GATE2:
            break
        used_t.add(ti)
        used_d.add(di)
        matches.append((ti, di))
    return matches, [j for j in range(nd) if j not in used_d]


def assoc_grid(tracks, recs):
    """网格哈希：5 m 格子，每检测在 3x3 邻域取最近未占用 track。"""
    nd = len(recs)
    if not tracks or nd == 0:
        return [], list(range(nd))
    grid = {}
    for i, t in enumerate(tracks):
        key = (int(t[0] // CELL), int(t[1] // CELL))
        grid.setdefault(key, []).append(i)
    used_t, matches = set(), []
    for j in range(nd):
        x, y = recs[j][0], recs[j][1]
        cx, cy = int(x // CELL), int(y // CELL)
        best, bestd = -1, GATE2
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for i in grid.get((cx + ox, cy + oy), ()):
                    if i in used_t:
                        continue
                    t = tracks[i]
                    d2 = (t[0] - x) ** 2 + (t[1] - y) ** 2
                    if d2 < bestd:
                        bestd, best = d2, i
        if best >= 0:
            used_t.add(best)
            matches.append((best, j))
    used_d = {j for _, j in matches}
    return matches, [j for j in range(nd) if j not in used_d]


# ---------------------------------------------------------------- 更新（三者共用）
def update(tracks, recs, matches, unmatched, alpha=0.6, beta=0.2):
    for ti, di in matches:
        tr = tracks[ti]
        rx = recs[di][0] - tr[0]
        ry = recs[di][1] - tr[1]
        tr[0] += alpha * rx
        tr[1] += alpha * ry
        tr[2] += beta * rx
        tr[3] += beta * ry
    for di in unmatched:
        tracks.append([recs[di][0], recs[di][1], recs[di][2], recs[di][3], 1])
    return tracks


VARIANTS = {
    "json_greedy": (decode_json, assoc_greedy),
    "bin_greedy": (decode_bin, assoc_greedy),
    "bin_grid": (decode_bin, assoc_grid),
}


# ---------------------------------------------------------------- 计时
def bench(variant, n, reps, seed):
    rng = np.random.default_rng(seed)
    rec0 = make_arrays(n, rng)
    payload = json_payload(rec0) if variant == "json_greedy" else rec0.tobytes()
    decode, assoc = VARIANTS[variant]

    rp = random.Random(seed)
    tracks = [[rp.uniform(-50, 50), rp.uniform(-20, 20), 0.0, 0.0, 1] for _ in range(n)]
    for _ in range(WARMUP):
        recs = decode(payload)
        m, u = assoc(tracks, recs)
        tracks = update(tracks, recs, m, u)[:n]

    ts = []
    for _ in range(reps):
        t0 = time.perf_counter_ns()
        recs = decode(payload)
        m, u = assoc(tracks, recs)
        tracks = update(tracks, recs, m, u)
        t1 = time.perf_counter_ns()
        tracks = tracks[:n]
        ts.append(t1 - t0)
    ts.sort()
    med = statistics.median(ts) / 1000.0
    # P0-1 (2026-11-30): the original run stored only the median and the p99, which
    # left the median-vs-mean question unresolvable from the archived JSON. The mean,
    # the sample standard deviation and the p95 are now recorded alongside them, so a
    # later reader can decide whether the median is a fair stand-in for the mean
    # service demand instead of having to assume it.
    mean = statistics.fmean(ts) / 1000.0
    sd = statistics.stdev(ts) / 1000.0 if len(ts) > 1 else 0.0
    return {"n": n, "median_us": med,
            "mean_us": mean,
            "sd_us": sd,
            "p95_us": ts[int(0.95 * (len(ts) - 1))] / 1000.0,
            "p99_us": ts[int(0.99 * (len(ts) - 1))] / 1000.0,
            "us_per_object": med / n}


def pin_and_boost(cpu: int = 2):
    """Bind the process to CPU `cpu` and raise its priority.

    POSIX: `os.sched_setaffinity` + `os.nice(-5)` (needs CAP_SYS_NICE, i.e. root;
    the nice call is skipped silently if it is denied). Windows: HIGH_PRIORITY_CLASS
    plus a process affinity mask, where GetCurrentProcess returns a pseudo-handle and
    must be declared restype=c_void_p or ctypes truncates it to int32 and
    SetProcessAffinityMask fails silently.
    """
    if os.name == "posix":
        try:
            os.sched_setaffinity(0, {cpu})
            try:
                os.nice(-5)
            except OSError:
                pass
            return sorted(os.sched_getaffinity(0)) == [cpu]
        except Exception as e:
            print(f"  pin failed: {e}", flush=True)
            return False

    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        k32.SetProcessAffinityMask.restype = wintypes.BOOL
        k32.SetPriorityClass.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        k32.SetPriorityClass.restype = wintypes.BOOL
        h = k32.GetCurrentProcess()
        ok_mask = bool(k32.SetProcessAffinityMask(h, ctypes.c_size_t(1 << cpu)))
        ok_prio = bool(k32.SetPriorityClass(h, 0x00000080))   # HIGH_PRIORITY_CLASS
        return ok_mask and ok_prio
    except Exception as e:
        print(f"  pin failed: {e}", flush=True)
        return False


def main() -> None:
    global OBJECT_SIZES
    reps, sessions, cool = 800, 3, 3.0
    out_path, pin = None, True
    a = sys.argv
    if "--sizes" in a:
        OBJECT_SIZES = tuple(int(x) for x in a[a.index("--sizes") + 1].split(","))
    if "--reps" in a:
        reps = int(a[a.index("--reps") + 1])
    if "--sessions" in a:
        sessions = int(a[a.index("--sessions") + 1])
    if "--cool" in a:
        cool = float(a[a.index("--cool") + 1])
    if "--json" in a:
        out_path = a[a.index("--json") + 1]
    if "--pilot" in a:
        reps, sessions, cool = 200, 1, 0.0
    if "--no-pin" in a:
        pin = False

    pinned = pin_and_boost() if pin else False
    info = {"platform": platform.platform(), "processor": platform.processor(),
            "machine": platform.machine(), "python": platform.python_version(),
            "numpy": np.__version__, "cpu_count": os.cpu_count(),
            "reps": reps, "sessions": sessions, "pinned": pinned,
            "record_bytes_binary": int(DT.itemsize)}

    all_rows = []
    for s in range(sessions):
        jobs = [(v, n) for v in VARIANTS for n in OBJECT_SIZES]
        random.Random(1000 + s).shuffle(jobs)
        if cool and s:
            time.sleep(cool)
        for (v, n) in jobs:
            r = bench(v, n, reps, seed=17 + n)
            r.update({"variant": v, "session": s})
            all_rows.append(r)
            print(f"  s{s} {v:<12s} n={n:3d}  {r['median_us']:9.2f} us  "
                  f"({r['us_per_object']:6.2f} us/obj)", flush=True)

    agg = {}
    for v in VARIANTS:
        for n in OBJECT_SIZES:
            rows = [r for r in all_rows if r["variant"] == v and r["n"] == n]
            vals = [r["median_us"] for r in rows]
            cell = {"median_us": statistics.median(vals),
                    "min_us": min(vals), "max_us": max(vals),
                    "spread_pct": (100.0 * (max(vals) - min(vals))
                                   / statistics.median(vals)) if len(vals) > 1 else 0.0}
            if rows and "mean_us" in rows[0]:
                for key in ("mean_us", "p95_us", "p99_us", "sd_us"):
                    cell[key] = statistics.median([r[key] for r in rows])
                cell["mean_over_median"] = cell["mean_us"] / cell["median_us"]
            agg[f"{v}|{n}"] = cell

    print("\n### 表 E1a 三实现的接收端成本（median of sessions，us）\n")
    print("| n | json+greedy | bin+greedy | bin+grid | codec gain | assoc gain | grid/json |")
    print("|---|---|---|---|---|---|---|")
    for n in OBJECT_SIZES:
        j = agg[f"json_greedy|{n}"]["median_us"]
        b = agg[f"bin_greedy|{n}"]["median_us"]
        g = agg[f"bin_grid|{n}"]["median_us"]
        print(f"| {n} | {j:.1f} | {b:.1f} | {g:.1f} | {j/b:.2f}x | {b/g:.2f}x | {g/j:.3f} |")

    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"info": info, "rows": all_rows, "agg": agg}, f,
                      indent=2, ensure_ascii=False)
        print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
