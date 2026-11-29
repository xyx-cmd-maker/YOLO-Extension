"""audit_2026-11-29.py — A′ 证据审计的独立复算（只读）。

用途：不复用 analysis/ 下任何模型代码，直接从 results/*.json 与原始 nuScenes
metadata 重算审计报告 `the reviewer/the reviewer-FEEDBACK-03-EVIDENCE-AUDIT.md` 中的每个数字。

与既有脚本的区别：
  * 自己实现插值（不 import capacity_map / gateway_sim 的 S(n)），用于交叉验证
  * 直接怀疑并检验 gateway_sim 的利用率分母（busy_time / span_eff）
  * 从 sample_annotation.json 重新数 1,166,187，从 npz 用最近秩重算分位数

只打印，不写任何文件。

    python analysis/audit_2026-11-29.py
"""

from __future__ import annotations

import json
import math
import os
import statistics
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
DATA = r"G:\yolo26-extension\data\nuscenes\v1.0-trainval"
HZ = 30.0
CORES = 1.0


def load(name):
    with open(os.path.join(RES, name), encoding="utf-8") as f:
        return json.load(f)


SM = load("service_model.json")
TR = load("nuscenes_trace.json")
CN = [float(x) for x in SM["curve_n"]]
CU = [float(x) for x in SM["curve_us"]]
K32 = float(SM["exponent_ge32"])


def S_lin(n):
    """实测曲线的分段线性插值（末端不外推，与 capacity_map 一致）。"""
    if n <= CN[0]:
        return CU[0]
    if n >= CN[-1]:
        return CU[-1]
    for i in range(1, len(CN)):
        if n <= CN[i]:
            return CU[i - 1] + (CU[i] - CU[i - 1]) * (n - CN[i - 1]) / (CN[i] - CN[i - 1])
    return CU[-1]


def S_pow(n):
    """替代插值：n>128 段按 n^1.60 走（用于量化插值选择带来的不确定性）。"""
    return S_lin(n) if n <= 128 else 1465.4 * (n / 128.0) ** K32


def load_of(n_cam, n_obj, S):
    return n_cam * HZ * S(n_obj) * 1e-6 / CORES


def saturate_n(n_cam):
    """单核 30 Hz 下，该相机数达到 100% 占用所需的每相机对象数。"""
    target = 1e6 / (n_cam * HZ)          # 允许的单条 message 服务时间 (us)
    lo, hi = 1.0, 3000.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if S_lin(mid) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def main():
    print("=" * 78)
    print("0. 服务曲线与两个不同的幂律指数")
    print("=" * 78)
    print(f"实测点 n = {CN}")
    print(f"实测 S(n) = {CU}")
    print(f"exponent_ge32 (fit_service_model, n>=32 的 4 点) = {K32:.4f}")
    mb = load("microbench_local.json")
    print(f"loglog_slope  (microbench, n>=4 的 7 点)        = {mb['loglog_slope']:.4f}")
    pts = [(32, 209.25), (64, 515.05), (128, 1465.4), (300, 14663.0)]
    xs = [math.log(a) for a, _ in pts]
    ys = [math.log(b) for _, b in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    k_alt = (sum((x - mx) * (y - my) for x, y in zip(xs, ys))
             / sum((x - mx) ** 2 for x in xs))
    print(f"若 n=300 取历史另一轮实测 14,663 us，则指数 = {k_alt:.3f} (+{(k_alt/K32-1)*100:.0f}%)")
    print("→ 指数 1.60 对 n=300 单点高度敏感，且该点自身的运行间离散最大。")

    print()
    print("=" * 78)
    print("1. 静态占用：两种插值口径")
    print("=" * 78)
    cases = [("R-mean", 6, 6.20), ("R-p99", 6, 30.0), ("R-max", 6, 77.0),
             ("W2", 5, 100.0), ("W3", 8, 200.0), ("W4", 12, 300.0)]
    print(f"{'case':8s} {'n':>6s} {'S_lin':>9s} {'S_pow':>9s} "
          f"{'load_lin':>9s} {'load_pow':>9s}")
    for name, nc, n in cases:
        print(f"{name:8s} {n:6.1f} {S_lin(n):9.1f} {S_pow(n):9.1f} "
              f"{load_of(nc,n,S_lin)*100:8.1f}% {load_of(nc,n,S_pow)*100:8.1f}%")
    print("→ W3 落在唯一一个跨 128→300 的插值缺口里：71.9% ~ 96.8%。")
    print("→ W4 在 n=300 有实测点，无插值不确定性，273.5%。")

    print()
    print("=" * 78)
    print("2. 单核饱和阈值（相机数 → 每相机对象数）")
    print("=" * 78)
    for nc in (5, 6, 8, 12):
        n = saturate_n(nc)
        print(f"  {nc:2d} 相机 @30Hz: n* = {n:6.1f}  "
              f"= {n/6.2034:5.1f}x 实测均值(6.20)  = {n/77:4.1f}x 实测最大帧(77)")
    print("→ A′ 一句话里的『≈100 objects/camera』不是 6 相机口径（应为 243）。")

    print()
    print("=" * 78)
    print("3. 链路占用（payload = n*(r+16)，100BASE-T1 = 11.25 MB/s）")
    print("=" * 78)
    for rb in (32, 192):
        row = []
        for name, nc, n in cases:
            u = nc * n * HZ * (rb + 16) / 11.25e6
            row.append(f"{name}={u*100:.1f}%")
        print(f"  rec={rb}B: " + "  ".join(row))

    print()
    print("=" * 78)
    print("4. gateway_sim 的利用率分母（核心缺陷 E-1）")
    print("=" * 78)
    print("  gateway_sim.run(): span_eff = span - WARMUP_S = 30 - 5 = 25")
    print("  但 recv_busy/link_busy 累加了全部 30 s 的到达")
    print("  => 每条 util 被乘以 30/25 = 1.20")
    print("  代入验证（报值 / 1.2 = 定义正确的占用，再与名义值比，残差即 E[S]/S(nominal)）：")
    pairs = [("W2 5x100", 5, 100.0, 20.3), ("W3 8x200", 8, 200.0, 113.5),
             ("W4 12x300", 12, 300.0, 274.3)]
    for name, nc, n, rep in pairs:
        nominal = load_of(nc, n, S_lin) * 100
        fixed = rep / 1.2
        print(f"    {name}: 报 {rep:6.1f}%  /1.2 = {fixed:6.1f}%   名义 {nominal:6.1f}%   "
              f"E[S]/S = {fixed/nominal:.3f}")
    print("  → 残差 1.08/0.98/0.84 来自 lognormal(CV=0.3) 的凸性增益与 n>=300 的 clamp，")
    print("    不是 113.5% 的来源；全部 20% 超报都来自分母。")
    print("  → W4 的巧合：名义 273.5% 与 228.6%x1.2=274.3% 几乎相等，缺陷在此行被掩盖。")

    print()
    print("=" * 78)
    print("5. 截断上限 q：截断表也继承了 x1.2")
    print("=" * 78)
    gs = load("gateway_sim.json")
    for r in gs["truncation"]:
        if not r["workload"].startswith("W4"):
            continue
        true_util = r["recv_util"] / 1.2
        print(f"  q={r['cap']:3d}  报 {r['recv_util']*100:6.1f}%  "
              f"真实 {true_util*100:6.1f}%  超时 {r['deadline_miss_frac']*100:5.1f}%")
    qstar = saturate_n(12)
    print(f"  → 可行上限不是 q=64（21%），而是 q* ≈ {qstar:.0f}"
          f"（{qstar/300*100:.0f}% 保留）。相差 2.5 倍。")

    print()
    print("=" * 78)
    print("6. 表 A5 的口径错配：c* 是『预算均值』，却拿去比『边际成本』")
    print("=" * 78)
    A_S = 200e-6
    for name, nc, n in cases:
        cstar = (1.0 / (nc * HZ) - A_S) / n * 1e6
        avg = S_lin(n) / n
        print(f"  {name:7s} n={n:5.1f}  c*={cstar:8.1f}us  "
              f"S(n)/n={avg:6.2f}us  avg/c*={avg/cstar:5.2f}  "
              f"load={load_of(nc,n,S_lin)*100:6.1f}%")
    print("  → W3: c*=19.8 而 S/n=20.16（avg/c*=1.02），同一行却写 marginal=35.6 与 slack。")
    print("  → 可比量是 S(n)/n；换成 S(n)/n 后 W3 判定为『已在边界上』，与 96.8% 自洽。")

    print()
    print("=" * 78)
    print("7. npz 分位数复算（最近秩，不做线性插值）")
    print("=" * 78)
    try:
        import numpy as np
    except Exception:
        print("  numpy 不可用，跳过")
        return
    d = np.load(os.path.join(RES, "nuscenes_counts.npz"), allow_pickle=False)
    c = d["counts"]
    ch = d["channel"]
    s = np.sort(c)
    def nr(q):
        k = min(len(s) - 1, math.ceil(q / 100.0 * len(s)) - 1)
        return int(s[k])
    print(f"  N={c.size}  mean={c.mean():.4f}  max={c.max()}  "
          f"sum(projected)={int(c.sum())}")
    print(f"  最近秩  p50={nr(50)} p90={nr(90)} p99={nr(99)} p99.9={nr(99.9)}")
    print(f"  已存    p50={TR['overall']['p50']} p90={TR['overall']['p90']} "
          f"p99={TR['overall']['p99']} p99.9={TR['overall']['p999']}")
    print(f"  重复计数：{int(c.sum())} / 1,166,187 = {c.sum()/1166187:.4f} "
          f"（{c.sum()-1166187} 次跨相机重复，物理上来自 FOV 重叠）")

    print()
    print("=" * 78)
    print("8. 从原始 metadata 重新数 annotation")
    print("=" * 78)
    sys.path.insert(0, os.path.join(ROOT, "analysis"))
    from nuscenes_trace import stream_array
    n_ann = sum(1 for _ in stream_array(os.path.join(DATA, "sample_annotation.json")))
    print(f"  sample_annotation.json 条目数 = {n_ann}")
    print(f"  论文声称 1,166,187 -> {'MATCH' if n_ann == 1166187 else 'MISMATCH'}")

    print()
    print("=" * 78)
    print("9. gateway_sim 是否带 Jensen 增益？（用其自身采样器）")
    print("=" * 78)
    import random
    import gateway_sim as G
    G.load_service_curve()
    rng = random.Random(7)
    for mean in (100, 200, 300):
        vals = [G.service_us(G.sample_n(rng, mean, 0.30)) for _ in range(200000)]
        print(f"  mean_n={mean:3d}: E[S]={statistics.fmean(vals):8.1f}us  "
              f"S(nominal)={G.service_us(mean):8.1f}us  "
              f"ratio={statistics.fmean(vals)/G.service_us(mean):.3f}")
    print("  → n=300 处 service_us 对 n>=300 做 clamp，均值反而低于名义值；")
    print("    n=200 处也仅 0.98。故 113.5% 不是方差效应，而是纯分母缺陷。")


if __name__ == "__main__":
    main()
