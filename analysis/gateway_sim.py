"""gateway_sim.py — 两级串联队列仿真（链路 -> 接收端）。

模型：
  每相机每帧产生一条 object-list message（n 条记录）。
  第 1 级：链路（字节速率受限，帧头/封装已计入字节数）
  第 2 级：接收端（反序列化 + 逐对象关联/更新）
  两级都是单服务台 FIFO、无抢占；store-and-forward。

因为服务时间在到达时已知、且无超越，串联队列可用精确递推：
  L_start = max(arrival, link_free);  L_end = L_start + svc_link
  R_start = max(L_end, recv_free);    R_end = R_start + svc_recv
  latency = R_end - arrival
（等价于事件驱动的离散仿真，但没有近似。）

用法：  python gateway_sim.py
输出：  results/gateway_sim.json + results/gateway_sim.md
"""

from __future__ import annotations

import json
import math
import os
import random
import statistics

ENVELOPE_B = 16

LINKS = {
    "CAN classic 500 kbit/s": 30_800.0,
    "CAN FD 2 Mbit/s (64B)": 199_700.0,
    "CAN FD 5 Mbit/s (64B)": 407_600.0,
    "100BASE-T1": 11_250_000.0,
    "1000BASE-T1": 112_500_000.0,
}

WORKLOADS = {
    "W0 3x16 @10Hz": (3, 16, 10),
    "W1 3x20 @20Hz": (3, 20, 20),
    "W2 5x100 @30Hz": (5, 100, 30),
    "W3 8x200 @30Hz": (8, 200, 30),
    "W4 12x300 @30Hz": (12, 300, 30),
}

A_S = 200e-6          # 每条 message 固定成本（**假设值**，仅 assumed 模式用）
B0_S = 20e-6          # 每对象固定成本（**假设值**）
B1_S = 0.20e-6        # 每对象每字节解析成本（**假设值**）
CV = 0.30             # 对象数的变异系数（lognormal）
SPAN_S = 30.0
WARMUP_S = 5.0

# ---- 实测服务时间曲线（results/service_model.json 存在时优先使用）
_SVC = None


def load_service_curve():
    global _SVC, _SVC_VARIANT, _EMPTY
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "results", "service_model.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        _SVC = (d["curve_n"], d["curve_us"])
        _SVC_VARIANT = d.get("primary_variant")
    e = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "results", "microbench_empty_pilot.json")
    if os.path.exists(e):
        with open(e, encoding="utf-8") as f:
            ed = json.load(f)
        src = ed.get("summary") or ed.get("variants") or {}
        _EMPTY = {k: float(v["median_of_sessions"]) for k, v in src.items()
                  if isinstance(v, dict) and "median_of_sessions" in v}
    return _SVC


def service_us(n: int, variant: str | None = None) -> float:
    """单条 message 的接收端服务时间（微秒）。优先用实测曲线插值。

    n <= 0 表示空 object list：它不是零成本消息，必须计实测 S(0)，
    不能落回曲线首点 S(1)（那是 n=1 的测量，不是 n=0）。
    """
    if _SVC is None:
        return (A_S + (B0_S + B1_S * 32) * n) * 1e6
    xs, ys = _SVC
    if n <= 0:
        v = variant or _SVC_VARIANT
        s0 = (_EMPTY or {}).get(v)
        if s0 is None:
            raise KeyError(
                f"no measured S(0) for variant {v!r}; "
                "n<=0 must not fall back to S(1) — see results/microbench_empty_pilot.json"
            )
        return s0
    if n <= xs[0]:
        return float(ys[0])
    if n >= xs[-1]:
        return float(ys[-1])
    for i in range(1, len(xs)):
        if n <= xs[i]:
            x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
            return float(y0 + (y1 - y0) * (n - x0) / (x1 - x0))
    return float(ys[-1])


def sample_n(rng: random.Random, mean: float, cv: float, pool=None,
             pool_floor_one: bool = False) -> int:
    """对象数抽样。pool 非空时按 nuScenes 实测分布做自助抽样（经验分布）。

    经验分布下 n=0 是合法值：204,894 个相机帧里有 37,257 个（18.18%）零对象。
    零对象帧仍是一条消息，接收端按实测 S(0)=2.70 us（json_greedy）计费。
    修复前这里用 max(1, ...) 把空帧抬成 1 个对象，等于把 S(0) 换成了曲线
    首点 S(1)=14.8 us；这是 2026-11-29 Codex 外部审计的 P0-A。
    pool_floor_one=True 只用于复现修复前口径的前后对照，正常结果不走这条路。

    合成 envelope（lognormal / 均值回退）分支的定义域：本仓库实际使用的
    workload 是均值 16~300、CV=0.30，P(round(X)=0) < 1e-20，所以这些运行
    不会抽到 0；但更小的均值可以产生 <1 的值，因此下界同样取 0 而不是 1，
    让两个分支对“空帧”的定义一致。上界不裁剪到实测曲线的 300：300 只是
    S(n) 曲线的最大节点，service_us() 对 n>300 已按端点 S(300) 计费；若把
    对象数也裁到 300，会静默改变 W4（均值 300）的 workload 定义和 B1/B5。
    """
    if pool is not None and len(pool):
        n = int(round(pool[rng.randrange(len(pool))]))
        return max(1, n) if pool_floor_one else max(0, n)
    if mean <= 1 or cv <= 0:
        return max(0, int(round(mean)))
    sigma2 = math.log(1.0 + cv * cv)
    mu = math.log(mean) - 0.5 * sigma2
    return max(0, int(round(rng.lognormvariate(mu, math.sqrt(sigma2)))))


def load_empirical():
    """读 results/nuscenes_counts.npz 的实测每帧目标数；失败返回 None。"""
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "results", "nuscenes_counts.npz")
    if not os.path.exists(p):
        return None
    try:
        import numpy as np
        d = np.load(p, allow_pickle=False)
        return [int(x) for x in d["counts"]]
    except Exception:
        return None


def gen_messages(n_cam, n_obj_mean, hz, record_bytes, phase, span, seed,
                 obj_cap=None, cv=CV, jitter_frac=0.0, pool=None,
                 pool_floor_one=False):
    """生成 message 列表：[(arrival_s, cam, n_obj, bytes), ...]"""
    rng = random.Random(seed)
    T = 1.0 / hz
    msgs = []
    for cam in range(n_cam):
        k = 0
        while True:
            t = phase(cam, n_cam, T) + k * T
            if t >= span:
                break
            n = sample_n(rng, n_obj_mean, cv, pool=pool,
                         pool_floor_one=pool_floor_one)
            if obj_cap is not None:
                n = min(n, obj_cap)
            if jitter_frac:
                t += rng.uniform(-jitter_frac * T, jitter_frac * T)
                if t < 0:
                    t = 0.0
            msgs.append((t, cam, n, n * (record_bytes + ENVELOPE_B)))
            k += 1
    msgs.sort(key=lambda m: m[0])
    return msgs


def run(n_cam, n_obj_mean, hz, record_bytes, link_Bps, phase, seed=0,
        obj_cap=None, span=SPAN_S, a_s=A_S, b0_s=B0_S, b1_s=B1_S,
        cv=CV, jitter_frac=0.0, pool=None, assumed=False, pool_floor_one=False):
    T = 1.0 / hz
    msgs = gen_messages(n_cam, n_obj_mean, hz, record_bytes, phase, span, seed,
                        obj_cap=obj_cap, cv=cv, jitter_frac=jitter_frac, pool=pool,
                        pool_floor_one=pool_floor_one)
    per_obj = b0_s + b1_s * record_bytes

    link_free = 0.0
    recv_free = 0.0
    lats = []
    link_busy = 0.0
    recv_busy = 0.0
    for (t, cam, n, nbytes) in msgs:
        svc_link = nbytes / link_Bps
        if assumed or _SVC is None:
            svc_recv = a_s + (b0_s + b1_s * record_bytes) * n
        else:
            svc_recv = service_us(n) * 1e-6

        l_start = max(t, link_free)
        l_end = l_start + svc_link
        link_free = l_end
        r_start = max(l_end, recv_free)
        r_end = r_start + svc_recv
        recv_free = r_end

        # 利用率必须与 span_eff 对齐：只累加预热之后的繁忙时间。
        # （2026-11-29 修复：旧版把全部 30 s 的 busy 除以 25 s，导致每条
        #   利用率被放大 span/span_eff = 1.20 倍。）
        if t >= WARMUP_S:
            link_busy += svc_link
            recv_busy += svc_recv
            lats.append(r_end - t)

    lats.sort()
    n_l = len(lats)
    if n_l == 0:
        return None

    def q(p):
        i = min(n_l - 1, max(0, int(round(p * (n_l - 1)))))
        return lats[i]

    span_eff = span - WARMUP_S
    return {
        "n_messages": n_l,
        "lat_mean_ms": statistics.fmean(lats) * 1e3,
        "lat_p50_ms": q(0.50) * 1e3,
        "lat_p95_ms": q(0.95) * 1e3,
        "lat_p99_ms": q(0.99) * 1e3,
        "lat_p999_ms": q(0.999) * 1e3,
        "lat_max_ms": lats[-1] * 1e3,
        "frame_period_ms": T * 1e3,
        "deadline_miss_frac": sum(1 for x in lats if x > T) / n_l,
        "link_util": link_busy / span_eff,
        "recv_util": recv_busy / span_eff,
        "msgs_per_s": n_l / span_eff,
    }


PHASES = {
    "aligned": lambda cam, n_cam, T: 0.0,
    "staggered": lambda cam, n_cam, T: (cam / n_cam) * T,
}


def sweep(assumed: bool = False) -> dict:
    out = {"runs": [], "params": {"A_s": A_S, "B0_s": B0_S, "B1_s_per_B": B1_S,
                                  "cv": CV, "span_s": SPAN_S, "warmup_s": WARMUP_S,
                                  "service_model": "assumed" if assumed else "measured"}}
    link = "100BASE-T1"
    for wname, (n_cam, n_obj, hz) in WORKLOADS.items():
        for rb in (32, 192):
            for pname, ph in PHASES.items():
                r = run(n_cam, n_obj, hz, rb, LINKS[link], ph, seed=12345,
                        assumed=assumed)
                if r is None:
                    continue
                r.update({"workload": wname, "record_bytes": rb, "link": link,
                          "phase": pname, "n_cam": n_cam, "n_obj": n_obj, "hz": hz})
                out["runs"].append(r)
    return out


def empirical_sweep(pool, pool_floor_one: bool = False) -> list:
    """用 nuScenes 实测「每帧每相机目标数」跑真实密度下的时延（6 相机 @30 Hz）。"""
    out = []
    link = "100BASE-T1"
    for rb in (32, 192):
        for pname, ph in PHASES.items():
            r = run(6, 6.2, 30, rb, LINKS[link], ph, seed=12345, pool=pool,
                    pool_floor_one=pool_floor_one)
            if r is None:
                continue
            r.update({"workload": "REAL nuScenes 6cam@30Hz", "record_bytes": rb,
                      "link": link, "phase": pname, "empirical": True})
            out.append(r)
    return out


def real_cost_sweep(pool, pool_floor_one: bool = False) -> list:
    """真实目标密度下，单对象成本 c 从 10 到 1000 us 扫一遍：什么时候开始 binding。

    2026-11-29 扩展：原扫描止于 200 us（负载仅 26.5%），图上永远看不到 binding；
    按 6 相机 / 30 Hz / 均值 6.2 对象，binding 点在 c≈864 us（含 200 us/消息固定开销）。
    这是**假设成本**的敏感性扫描，不是实测曲线。
    """
    out = []
    link = "100BASE-T1"
    for c_us in (10, 25, 50, 100, 200, 400, 600, 800, 900, 1000):
        r = run(6, 6.2, 30, 32, LINKS[link], PHASES["staggered"], seed=12345,
                pool=pool, b0_s=c_us * 1e-6, b1_s=0.0, assumed=True,
                pool_floor_one=pool_floor_one)
        if r is None:
            continue
        r.update({"c_us": c_us})
        out.append(r)
    return out


def truncation_sweep() -> list:
    """截断实验：把每相机对象数上限压到 q，看接收端负载与尾延迟如何回落。

    注意：这里只量化**时延/负载**一侧；精度代价需要真实数据 + 跟踪器才能测，
    本脚本不声称任何精度结论。
    """
    out = []
    link = "100BASE-T1"
    cases = [("W4 12x300 @30Hz", 32), ("W3 8x200 @30Hz", 32), ("W2 5x100 @30Hz", 192)]
    for wname, rb in cases:
        n_cam, n_obj, hz = WORKLOADS[wname]
        for q in (16, 32, 64, 100, 150, 200, 300):
            if q > n_obj:
                continue
            r = run(n_cam, n_obj, hz, rb, LINKS[link], PHASES["staggered"],
                    seed=12345, obj_cap=q)
            if r is None:
                continue
            r.update({"workload": wname, "record_bytes": rb, "cap": q,
                      "kept_frac": q / n_obj})
            out.append(r)
    return out


def _p0a_section(d: dict) -> list:
    """P0-A（零对象帧按 n=0 计费）修复前后的对照表。

    `before_p0a` 由同一脚本以 pool_floor_one=True 重跑得到，只用于对照，
    不参与任何结论；`d["empirical"] / d["real_cost"]` 是修复后的主口径。
    """
    b = d.get("before_p0a") or {}
    if not b:
        return []
    emp_a = d.get("empirical", [])
    emp_b = b.get("empirical", [])
    rc_a = d.get("real_cost", [])
    rc_b = b.get("real_cost", [])
    pool = d.get("empirical_pool") or {}

    L = ["## P0-A 重跑说明：零对象帧按 n=0 计费（2026-11-29）\n"]
    L.append(
        "**为什么重跑。** 外部审计（Codex）指出 `sample_n()` 的经验分布分支用 "
        "`max(1, ...)` 把零对象帧强制成 1 个对象，与论文的三条约定冲突："
        f"nuScenes 的 {pool.get('n_frames', 204894):,} 个相机帧里有 "
        f"{pool.get('zero_frames', 37257):,} 个零对象帧"
        f"（{pool.get('zero_frac', 0.1818) * 100:.2f}%）；“an empty list is still "
        "a message”；实测空消息代价 S(0)=2.70 µs（json_greedy）/ 2.10 µs（binary）。"
        "修复后 B3 的零对象帧按实测 S(0) 计费；B4 是假设单对象成本的敏感性扫描"
        "（`assumed=True`），空帧只计 200 µs/消息的固定成本，不再被抬成 1 个对象"
        "而多计一个 c；B1/B2/B5 的合成 workload 不经过经验分布，数字不变。\n"
    )
    L.append(
        "**口径。** 零对象帧仍然产生一条消息（每相机每帧一条），在链路与接收端"
        "两级队列里各占一个到达。B3 的接收端服务时间取实测 S(0)，不再回落到曲线"
        "首点 S(1)=14.8 µs；B4 的接收端服务时间按该扫描自己的假设式 "
        "200 µs + c·n 计，n=0 时只剩 200 µs 固定成本。链路字节沿用 §3.1 的 "
        "`n*(r+16 B)` 模型，n=0 时为 0 B（修复前 n 被抬成 1，空帧还会计 "
        "(r+16) B）；该模型对空帧不另加帧头，链路在本组参数下不是 binding "
        "约束，本次未改动字节模型，以免改变非空帧的对照数字。\n"
    )
    L.append(
        "**改动前后对照。** `before` = 修复前口径（n=0 抬成 1，由同一脚本以 "
        "`pool_floor_one=True` 复现，接收端曲线不变）；`after` = 本文件主口径。\n"
    )

    pairs = []
    if emp_a and emp_b:
        L.append("表 B0a 真实 nuScenes 密度（B3）修复前后\n")
        L.append("| rec | phase | p99 before ms | p99 after ms | 超时率 before | 超时率 after | 接收端占用 before | 接收端占用 after |")
        L.append("|---|---|---|---|---|---|---|---|")
        for rb in (32, 192):
            for ph in ("aligned", "staggered"):
                a = next((r for r in emp_a if r["record_bytes"] == rb
                          and r["phase"] == ph), None)
                bb = next((r for r in emp_b if r["record_bytes"] == rb
                           and r["phase"] == ph), None)
                if not a or not bb:
                    continue
                pairs.append((bb, a))
                L.append(
                    f"| {rb} B | {ph} | {bb['lat_p99_ms']:.3f} | {a['lat_p99_ms']:.3f} | "
                    f"{bb['deadline_miss_frac']*100:.1f}% | {a['deadline_miss_frac']*100:.1f}% | "
                    f"{bb['recv_util']*100:.2f}% | {a['recv_util']*100:.2f}% |")
        L.append("")

    if rc_a and rc_b:
        L.append("表 B0b 真实密度下单对象成本 c 扫描（B4，phase-staggered）修复前后\n")
        L.append("| c (µs) | p99 before ms | p99 after ms | 超时率 before | 超时率 after | 接收端占用 before | 接收端占用 after |")
        L.append("|---|---|---|---|---|---|---|")
        for c in [r["c_us"] for r in rc_a]:
            a = next((r for r in rc_a if r["c_us"] == c), None)
            bb = next((r for r in rc_b if r["c_us"] == c), None)
            if not a or not bb:
                continue
            pairs.append((bb, a))
            L.append(
                f"| {c:.0f} | {bb['lat_p99_ms']:.2f} | {a['lat_p99_ms']:.2f} | "
                f"{bb['deadline_miss_frac']*100:.1f}% | {a['deadline_miss_frac']*100:.1f}% | "
                f"{bb['recv_util']*100:.1f}% | {a['recv_util']*100:.1f}% |")
        L.append("")

    if pairs:
        rel_p99 = [(a["lat_p99_ms"] - bb["lat_p99_ms"]) / bb["lat_p99_ms"]
                   for bb, a in pairs if bb["lat_p99_ms"]]
        rel_util = [(a["recv_util"] - bb["recv_util"]) / bb["recv_util"]
                    for bb, a in pairs if bb["recv_util"]]
        miss_pp = [(a["deadline_miss_frac"] - bb["deadline_miss_frac"]) * 100
                   for bb, a in pairs]
        flips = sum(1 for bb, a in pairs
                    if (bb["deadline_miss_frac"] > 0) != (a["deadline_miss_frac"] > 0))
        phase_ok = True
        for x in (emp_a, emp_b):
            for rb in (32, 192):
                al = next((r for r in x if r["record_bytes"] == rb
                           and r["phase"] == "aligned"), None)
                st = next((r for r in x if r["record_bytes"] == rb
                           and r["phase"] == "staggered"), None)
                if al and st and not st["lat_p99_ms"] < al["lat_p99_ms"]:
                    phase_ok = False
        i_w = min(range(len(miss_pp)), key=lambda i: miss_pp[i])
        bb_w, a_w = pairs[i_w]
        where = (f"B4 c={bb_w['c_us']:.0f} µs" if "c_us" in bb_w
                 else f"B3 {bb_w['record_bytes']} B {bb_w['phase']}")
        miss_txt = (
            f"超时率变化范围 [{min(miss_pp):+.1f}, {max(miss_pp):+.1f}] 个百分点，"
            f"最大下降 {abs(min(miss_pp)):.1f} 个百分点（{where}："
            f"{bb_w['deadline_miss_frac']*100:.1f}% → {a_w['deadline_miss_frac']*100:.1f}%）"
        )
        p99_txt = (f"p99 的最大下降幅度 {abs(min(rel_p99))*100:.2f}%（无上升行）"
                   if max(rel_p99) <= 1e-12 else
                   f"p99 最大上升 {max(rel_p99)*100:+.2f}%")
        zero_c = [r["c_us"] for r in rc_a if r["deadline_miss_frac"] == 0]
        full_c = [r["c_us"] for r in rc_a if r["deadline_miss_frac"] >= 1.0]
        mid_c = [r["c_us"] for r in rc_a if 0 < r["deadline_miss_frac"] < 1.0]
        b4_txt = (f"B4 中 c≤{max(zero_c):.0f} µs 无超时、"
                  f"c≥{min(full_c):.0f} µs 全超时"
                  + (f"、c={','.join(f'{c:.0f}' for c in mid_c)} µs 部分超时"
                     if mid_c else "") + "；")
        L.append(
            f"**结论。** 对照的 {len(pairs)} 行里，{p99_txt}；接收端占用的最大相对变化 "
            f"{max(rel_util, key=abs)*100:+.2f}%；{miss_txt}。deadline-miss 的"
            f"零/非零判定翻转 {flips} 行，相位排序（B3 中 staggered 的 p99 低于 "
            f"aligned）在两种口径下{'都保持' if phase_ok else '并非全部保持，需逐行检查'}。"
            "B4 只有 phase-staggered 一条臂（相位对照在 B3），本次没有增加新臂。"
            f"{b4_txt}这些定性判定在修复前后不变，但饱和边界附近的数值有可见变化，"
            "引用 B4 时须用本文件的新值。\n"
        )
    return L


def md_report(d: dict) -> str:
    L = _p0a_section(d) + ["### 表 B1 两级串联队列：相位对齐 vs 错开（100BASE-T1）\n"]
    L.append("| workload | rec | phase | p50 ms | p99 ms | p99.9 ms | max ms | 超时率 | 链路占用 | 接收端占用 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in d["runs"]:
        L.append(f"| {r['workload']} | {r['record_bytes']} B | {r['phase']} | "
                 f"{r['lat_p50_ms']:.2f} | {r['lat_p99_ms']:.2f} | {r['lat_p999_ms']:.2f} | "
                 f"{r['lat_max_ms']:.2f} | {r['deadline_miss_frac']*100:.1f}% | "
                 f"{r['link_util']*100:.1f}% | {r['recv_util']*100:.1f}% |")

    L.append("\n### 表 B2 截断上限 q 对负载/时延的影响（相位错开）\n")
    L.append("| workload | rec | q | 保留比例 | p50 ms | p99 ms | 超时率 | 接收端占用 | 链路占用 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for r in d.get("truncation", []):
        L.append(f"| {r['workload']} | {r['record_bytes']} B | {r['cap']} | "
                 f"{r['kept_frac']*100:.0f}% | {r['lat_p50_ms']:.2f} | {r['lat_p99_ms']:.2f} | "
                 f"{r['deadline_miss_frac']*100:.1f}% | {r['recv_util']*100:.1f}% | "
                 f"{r['link_util']*100:.1f}% |")
    if d.get("empirical"):
        L.append("\n### 表 B3 真实 nuScenes 目标密度（6 相机 @30 Hz，100BASE-T1）\n")
        L.append("| rec | phase | p50 ms | p99 ms | p99.9 ms | max ms | 超时率 | 链路占用 | 接收端占用 |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for r in d["empirical"]:
            L.append(f"| {r['record_bytes']} B | {r['phase']} | {r['lat_p50_ms']:.2f} | "
                     f"{r['lat_p99_ms']:.2f} | {r['lat_p999_ms']:.2f} | {r['lat_max_ms']:.2f} | "
                     f"{r['deadline_miss_frac']*100:.1f}% | {r['link_util']*100:.1f}% | "
                     f"{r['recv_util']*100:.1f}% |")
    if d.get("real_cost"):
        L.append("\n### 表 B4 真实密度下：单对象成本 c 扫描（32 B，100BASE-T1）\n")
        L.append("| c (us) | p50 ms | p99 ms | p99.9 ms | 超时率 | 接收端占用 |")
        L.append("|---|---|---|---|---|---|")
        for r in d["real_cost"]:
            L.append(f"| {r['c_us']:.0f} | {r['lat_p50_ms']:.2f} | {r['lat_p99_ms']:.2f} | "
                     f"{r['lat_p999_ms']:.2f} | {r['deadline_miss_frac']*100:.1f}% | "
                     f"{r['recv_util']*100:.1f}% |")
    if d.get("runs_assumed"):
        L.append("\n### 表 B5 实测服务时间 vs 原假设（32 B，相位错开）\n")
        L.append("| workload | 假设: p99 ms | 实测: p99 ms | 假设: 接收端 | 实测: 接收端 | 假设超时率 | 实测超时率 |")
        L.append("|---|---|---|---|---|---|---|")
        for a in d["runs"]:
            if a["record_bytes"] != 32 or a["phase"] != "staggered":
                continue
            b = next((x for x in d["runs_assumed"]
                      if x["workload"] == a["workload"] and x["record_bytes"] == 32
                      and x["phase"] == "staggered"), None)
            if not b:
                continue
            L.append(f"| {a['workload']} | {b['lat_p99_ms']:.1f} | {a['lat_p99_ms']:.1f} | "
                     f"{b['recv_util']*100:.0f}% | {a['recv_util']*100:.0f}% | "
                     f"{b['deadline_miss_frac']*100:.0f}% | {a['deadline_miss_frac']*100:.0f}% |")
    return "\n".join(L)


def main() -> None:
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    load_service_curve()
    d = sweep(assumed=False)
    d["truncation"] = truncation_sweep()
    pool = load_empirical()
    if pool:
        d["empirical"] = empirical_sweep(pool)
        d["real_cost"] = real_cost_sweep(pool)
        d["empirical_pool"] = {
            "n_frames": len(pool),
            "zero_frames": sum(1 for x in pool if x == 0),
            "zero_frac": round(sum(1 for x in pool if x == 0) / len(pool), 6),
            "mean": round(sum(pool) / len(pool), 6),
            "max": max(pool),
        }
        # 修复前口径（n=0 抬成 1）只用于 P0-A 的前后对照；不是主结果。
        d["before_p0a"] = {
            "note": ("pre-fix policy: pool draws floored at 1; kept only for the "
                     "P0-A before/after table, superseded by empirical/real_cost"),
            "empirical": empirical_sweep(pool, pool_floor_one=True),
            "real_cost": real_cost_sweep(pool, pool_floor_one=True),
        }
    if _SVC is not None:
        d["runs_assumed"] = sweep(assumed=True)["runs"]
        d["service_curve"] = {"n": _SVC[0], "us": _SVC[1]}
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "gateway_sim.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
    md = md_report(d)
    with open(os.path.join(out_dir, "gateway_sim.md"), "w", encoding="utf-8") as f:
        f.write(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
