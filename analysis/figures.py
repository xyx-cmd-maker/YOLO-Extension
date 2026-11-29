"""figures.py — 从 results/*.json 生成论文图（英文标签，避免缺字库）。

输出： results/figures/fig1_link_util.png
      results/figures/fig2_binding_frontier.png
      results/figures/fig3_phase_effect.png
      results/figures/fig4_truncation.png
"""

from __future__ import annotations

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
os.makedirs(FIG, exist_ok=True)

with open(os.path.join(RES, "capacity_map.json"), encoding="utf-8") as f:
    cap = json.load(f)
with open(os.path.join(RES, "gateway_sim.json"), encoding="utf-8") as f:
    sim = json.load(f)

WORKLOADS = list(cap["workloads"].keys())
SHORT = [w.split()[0] for w in WORKLOADS]

# --- 出版样式（scientific-visualization：无衬线、≥7 pt、色盲友好、300 dpi + 矢量） ---
plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "font.size": 8,
    "axes.labelsize": 9,
    "axes.titlesize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 7.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
})
# Okabe-Ito 子集（色盲安全）
C_BLUE, C_ORANGE, C_GREEN, C_RED, C_GREY = "#0072B2", "#E69F00", "#009E73", "#D55E00", "#666666"


def _save(fig, name: str, dpi: int = 300) -> None:
    """PNG（300 dpi）+ PDF（矢量），供投稿与审阅各取所需。"""
    fig.savefig(os.path.join(FIG, name + ".png"), dpi=dpi)
    fig.savefig(os.path.join(FIG, name + ".pdf"))
    plt.close(fig)


def fig1_link_util() -> None:
    """100BASE-T1 上的链路占用：32 B vs 192 B。

    2026-11-29 重画：旧版是 5 种链路 × 8 工况的 log10 热图，标题写 "red = binding"
    但色标并不以 100% 为中心，且只有 32 B——无法支撑 §4.3「首个瓶颈随记录长度切换」。
    现只画 100BASE-T1 的两条记录长度，并把 100% 画成参考线。
    """
    u32 = [cap["workloads"][w]["link_util"]["32"]["100BASE-T1"] * 100 for w in WORKLOADS]
    u192 = [cap["workloads"][w]["link_util"]["192"]["100BASE-T1"] * 100 for w in WORKLOADS]
    xs = np.arange(len(WORKLOADS))
    w = 0.38
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    b1 = ax.bar(xs - w / 2, u32, w, label="32 B records", color=C_BLUE)
    b2 = ax.bar(xs + w / 2, u192, w, label="192 B records", color=C_ORANGE)
    ax.set_yscale("log")
    ax.set_ylim(0.1, 400)
    ax.axvline(4.5, color=C_GREY, ls=":", lw=0.8)
    ax.text(2.2, 260, "synthetic envelope", ha="center", fontsize=7, color=C_GREY)
    ax.text(6.2, 260, "observed density", ha="center", fontsize=7, color=C_GREY)
    ax.axhline(100, color=C_GREY, ls="--", lw=1)
    ax.text(len(WORKLOADS) - 0.4, 110, "capacity (100%)", ha="right", va="bottom",
            fontsize=7, color=C_GREY)
    for bars in (b1, b2):
        for r in bars:
            h = r.get_height()
            ax.text(r.get_x() + r.get_width() / 2, h * 1.12, f"{h:.3g}",
                    ha="center", va="bottom", fontsize=6)
    ax.set_xticks(xs)
    ax.set_xticklabels(SHORT, fontsize=8)
    ax.set_ylabel("link utilization (%, log)")
    ax.set_title("Payload load on 100BASE-T1 for the eight workloads", fontsize=9)
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    _save(fig, "fig1_link_util")


def fig2_frontier() -> None:
    """容量前沿：6 相机 / 30 Hz / 1 核下，接收端负载随每相机对象数变化。

    2026-11-29 重设计：log-log 折线 + 100% 上限线 + 实测密度竖线 + 交点标注。
    直接回答"在哪个 n 上 bind"，而不是让读者自己用 c* 做除法。
    """
    sm = json.load(open(os.path.join(RES, "service_model.json"), encoding="utf-8"))
    curves = sm["bracket"]["curves"]
    ns = np.arange(1, 301)
    styles = {"json_greedy": ("-", C_RED, "json+greedy (baseline)"),
              "bin_greedy": ("--", C_ORANGE, "bin+greedy"),
              "bin_grid": ("-.", C_GREEN, "bin+grid")}
    fig, ax = plt.subplots(figsize=(6.4, 3.7))
    for v, cv in curves.items():
        ls, col, lab = styles[v]
        S = np.interp(ns, cv["n"], cv["us"])
        ax.plot(ns, 6 * 30 * S * 1e-6 * 100, ls, color=col, lw=1.7, label=lab)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.axvspan(1, 77, color=C_BLUE, alpha=0.07, lw=0)
    ax.axhline(100, color="black", ls=":", lw=1)
    ax.text(1.08, 122, "capacity (one core)", fontsize=7.5)
    ax.text(8.5, 2100, "observed density ($n\\leq$ 77)", fontsize=7, color=C_BLUE)
    ax.plot([262.4], [100], "o", color=C_RED, ms=7, mfc="white", mew=1.5, zorder=5)
    ax.annotate("262", xy=(262.4, 100), xytext=(300, 150), fontsize=7.5, color=C_RED,
                ha="center", va="bottom")
    ax.text(1.08, 4.5, "at $n$ = 300:  bin+greedy 99.7% (unresolved),  bin+grid 28%",
            fontsize=6.5, color=C_GREY)
    ax.set_xlim(1, 340)
    ax.set_ylim(0.05, 4000)
    ax.set_xlabel("objects per camera per frame, $n$")
    ax.set_ylabel("receiver load (% of one core, log)")
    ax.set_title("Six cameras at 30 Hz: receiver load against object count", fontsize=9)
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    _save(fig, "fig2_binding_frontier")


def fig3_phase_effect() -> None:
    """相位对齐 vs 错开：p99 延迟按帧周期归一化，1.0 = 期限。

    2026-11-29 重画：旧版画 p50（毫秒），而期限是尾事件——W3 的 3.4% 错过在 p50 上
    根本看不见，等于用中位数图冒充尾部证据。现改为 p99/帧周期，并把 1.0 画成期限线。
    """
    runs = sim["runs"]
    keys = []
    for r in runs:
        k = (r["workload"], r["record_bytes"])
        if k not in keys:
            keys.append(k)
    labels, pa, ps, ma, ms = [], [], [], [], []
    for (w, rb) in keys:
        a = next(r for r in runs if r["workload"] == w and r["record_bytes"] == rb and r["phase"] == "aligned")
        s = next(r for r in runs if r["workload"] == w and r["record_bytes"] == rb and r["phase"] == "staggered")
        if max(a["recv_util"], s["recv_util"]) >= 1.0:
            continue  # 饱和工况另图讨论（W4 两种相位都是 100% 错过）
        if max(a["recv_util"], s["recv_util"]) < 0.10:
            continue  # 负载 <10% 时 p99/T 近 0，画进来只会稀释对比
        labels.append(f"{w.split()[0]}\n{rb} B")
        pa.append(a["lat_p99_ms"] / a["frame_period_ms"])
        ps.append(s["lat_p99_ms"] / s["frame_period_ms"])
        ma.append(a["deadline_miss_frac"] * 100)
        ms.append(s["deadline_miss_frac"] * 100)
    xs = np.arange(len(labels))
    w = 0.38
    fig, ax = plt.subplots(figsize=(7.2, 3.5))
    ba = ax.bar(xs - w / 2, pa, w, label="phase-aligned", color=C_RED)
    bs = ax.bar(xs + w / 2, ps, w, label="phase-staggered", color=C_BLUE)
    ax.axhline(1.0, color=C_GREY, ls="--", lw=1)
    ax.text(-0.45, 1.03, "frame deadline", ha="left", va="bottom",
            fontsize=7, color=C_GREY)
    for bars, miss in ((ba, ma), (bs, ms)):
        for r, mv in zip(bars, miss):
            top = max(r.get_height(), 0.02)
            txt = f"{mv:.1f}% missed" if mv > 0 else "0%"
            ax.text(r.get_x() + r.get_width() / 2, top * 1.06, txt, ha="center",
                    va="bottom", fontsize=6,
                    color=C_ORANGE if mv > 0 else C_GREY)
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=7.5)
    ax.set_ylabel("p99 latency / frame period")
    ax.set_ylim(0, max(pa + ps) * 1.35)
    ax.set_title("Phase staggering removes deadline misses below receiver saturation", fontsize=9)
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    _save(fig, "fig3_phase_effect")


def fig4_truncation() -> None:
    tr = [r for r in sim["truncation"] if r["workload"].startswith("W4")]
    if not tr:
        return
    tr.sort(key=lambda r: r["cap"])
    caps = [r["cap"] for r in tr]
    util = [r["recv_util"] * 100 for r in tr]
    p99 = [r["lat_p99_ms"] for r in tr]
    fig, ax1 = plt.subplots(figsize=(6.4, 3.4))
    ax1.plot(caps, util, "o-", color=C_BLUE, label="receiver utilization")
    ax1.axhline(100, color=C_GREY, ls="--", lw=1)
    # 解析反解值（不是从扫描点插值出来的）：S(q*)=1/(N f)
    q_star = 174.2
    ax1.axvline(q_star, color=C_RED, ls=":", lw=1)
    ax1.text(q_star + 4, ax1.get_ylim()[1] * 0.55,
             f"$q^\\ast$ = {q_star:.0f}\n(inverted from the measured curve)",
             fontsize=7, color=C_RED)
    ax1.set_xlabel("per-camera object cap $q$ (records kept per frame)")
    ax1.set_ylabel("receiver utilization (%)")
    ax1.set_ylim(0, max(util) * 1.08)
    ax2 = ax1.twinx()
    ax2.plot(caps, p99, "s--", color=C_ORANGE, label="p99 latency")
    ax2.set_yscale("log")
    ax2.set_ylabel("p99 latency (ms, log)")
    ax2.spines["right"].set_visible(True)
    ax1.set_title("W4 (12 cameras x 300 objects, 32 B): capping each camera at $q^\\ast$ reaches the capacity boundary",
                  fontsize=9)
    fig.tight_layout()
    _save(fig, "fig4_truncation")


def fig5_real_density() -> None:
    """(a) 真实 nuScenes 目标数分布；(b) 假设每对象成本 c 的敏感性扫描。

    2026-11-29 修订：(a) 改 log y 以显示尾部；(b) 扫描扩到 1000 us/对象，
    使 binding 点（c ≈ 864 us，含 200 us/消息固定开销）真正出现在图上。
    (b) 是**假设成本**扫描，不是实测曲线。
    """
    npz = os.path.join(RES, "nuscenes_counts.npz")
    if not os.path.exists(npz) or not sim.get("real_cost"):
        return
    d = np.load(npz, allow_pickle=False)
    counts = d["counts"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.6, 3.4))
    ax1.hist(counts, bins=range(0, int(counts.max()) + 2), color=C_BLUE, alpha=0.9)
    ax1.set_yscale("log")
    ax1.set_xlabel("objects per camera per frame (nuScenes keyframes)")
    ax1.set_ylabel("camera frames (log)")
    ax1.set_title(f"mean {counts.mean():.1f}, p99 {np.percentile(counts, 99):.0f}, "
                  f"max {counts.max():.0f}", fontsize=9)
    ax1.grid(alpha=0.3, axis="y")

    cs = [r["c_us"] for r in sim["real_cost"]]
    util = [r["recv_util"] * 100 for r in sim["real_cost"]]
    ax2.plot(cs, util, "o-", color=C_RED)
    ax2.axhline(100, color=C_GREY, ls="--", lw=1)
    ax2.text(cs[-1], 104, "capacity", ha="right", va="bottom", fontsize=7, color=C_GREY)
    ax2.set_xlabel(r"assumed per-object cost $c$ ($\mu$s)")
    ax2.set_ylabel("receiver utilization (%)")
    ax2.set_title("receiver binds at $c\\approx$864 $\\mu$s (observed mean density)", fontsize=9)
    ax2.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    _save(fig, "fig5_real_density")


if __name__ == "__main__":
    fig1_link_util()
    fig2_frontier()
    fig3_phase_effect()
    fig4_truncation()
    fig5_real_density()
    for n in sorted(os.listdir(FIG)):
        p = os.path.join(FIG, n)
        print(f"{n:32s} {os.path.getsize(p):8d} B")
