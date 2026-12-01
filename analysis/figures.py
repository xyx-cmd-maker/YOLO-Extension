"""figures.py — publication figures for the gateway-capacity paper.

Rebuilt 2026-11-29 around a single visual language (analysis/figstyle.py):
Okabe--Ito palette, fixed colour/marker per implementation, no in-figure
titles (the paper caption carries them), 8 pt serif body, 7 pt ticks,
light value-axis grid, 600 dpi PNG + vector PDF.

Outputs (results/figures/):
    fig1_link_util           per-camera capacity vs record size, 3/6/12 cameras
    fig2_binding_frontier    receiver load vs objects per camera, 3 variants
    fig3_phase_effect        p99 / frame period, aligned vs staggered
    fig4_truncation          W4 utilisation and p99 vs per-camera cap
    fig5_real_density        nuScenes counts + assumed-cost sweep
"""

from __future__ import annotations

import json
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.ticker import LogLocator, MultipleLocator, NullFormatter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import figstyle as fs  # noqa: E402

ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
os.makedirs(FIG, exist_ok=True)

fs.apply()

# Display names: internal keys stay as they are in the result files, but no
# code identifier reaches a figure legend.
LABEL = {
    "json_greedy": "JSON-greedy",
    "bin_greedy": "binary-greedy",
    "bin_grid": "binary-grid",
}

with open(os.path.join(RES, "capacity_map.json"), encoding="utf-8") as f:
    cap = json.load(f)
with open(os.path.join(RES, "gateway_sim.json"), encoding="utf-8") as f:
    sim = json.load(f)


def _log_minor() -> LogLocator:
    return LogLocator(base=10.0, subs=np.arange(2, 10), numticks=100)


def fig1_link_util() -> None:
    """Capacity frontier: objects per camera against per-record bytes.

    Two budgets on one axis, as the caption and Sec. 4.3 require.  The link
    admits

        n_link(r) = R_link / (N_cam * f * (r + 16)),

    where R_link is the 100BASE-T1 *effective payload* rate.  The
    wire_bytes.json string is explicit that 11.25 MB/s already includes the
    0.90 efficiency factor, so applying 0.90 again would give 1172 instead
    of the paper's 1302 at six cameras and 32 B.

    The receiver threshold does not depend on the record size, so it is a
    horizontal line.  capacity_map.json stores the baseline (json_greedy)
    threshold per camera count; the bin_greedy threshold is inverted from
    service_model.json with the same piecewise-linear rule and matches
    Table 4.2.  Both twelve-camera thresholds are drawn; the six-camera
    baseline value is printed for the record but not drawn, because a
    full-width six-camera line would cross the twelve-camera curve at
    r ~ 103 B, an intersection that pairs nothing.
    """
    with open(os.path.join(RES, "wire_bytes.json"), encoding="utf-8") as f:
        wb = json.load(f)
    with open(os.path.join(RES, "service_model.json"), encoding="utf-8") as f:
        sm = json.load(f)
    m = re.search(r"([0-9.]+)\s*MB/s", wb["link"])
    if m is None:
        raise ValueError(f"no MB/s rate in wire_bytes.json: {wb['link']!r}")
    r_link = float(m.group(1)) * 1e6      # B/s, already 90 % of line rate
    envelope = 16.0
    hz = 30.0

    # receiver thresholds: identical across record lengths, one per N_cam
    recv = {}
    for w, v in cap["workloads"].items():
        values = [v["receiver"][k]["saturation_n"] for k in v["receiver"]]
        assert all(x == values[0] for x in values), (w, values)
        if values[0] is None:
            continue
        key = (int(v["n_cam"]), float(v["hz"]))
        if key in recv:
            assert abs(recv[key] - values[0]) < 1e-9, (w, key, recv[key], values[0])
        recv[key] = values[0]
    thr6, thr12 = recv[(6, 30)], recv[(12, 30)]

    r = np.linspace(32.0, 192.0, 241)
    cams = ((3, fs.SKY, (0, (1.0, 1.4))),
            (6, fs.BLUE, (0, (5.0, 2.0))),
            (12, fs.BLUE_DARK, "-"))
    caps = {(n, rr): r_link / (n * hz * (rr + envelope))
            for n in (3, 6, 12) for rr in (32.0, 192.0)}
    cam_color = {3: fs.SKY, 6: fs.BLUE, 12: fs.BLUE_DARK}

    fig, ax = plt.subplots(figsize=(fs.COL1, 2.00), layout="constrained")
    for n, color, ls in cams:
        ax.plot(r, r_link / (n * hz * (r + envelope)), color=color, ls=ls,
                lw=0.9, label=f"{n} cameras", zorder=3)

    # endpoint markers, with only the two caps named in the caption
    for n in (6, 12):
        for rr in (32.0, 192.0):
            ax.plot([rr], [caps[(n, rr)]], marker="o", ms=2.8,
                    color=cam_color[n], ls="none", zorder=4)
    ax.text(33.5, caps[(6, 32.0)] * 1.035, f"{caps[(6, 32.0)]:.0f}",
            ha="left", va="bottom", fontsize=6.2, color=fs.BLUE)
    ax.text(190.5, caps[(12, 192.0)] * 0.968, f"{caps[(12, 192.0)]:.0f}",
            ha="right", va="top", fontsize=6.2, color=fs.BLUE_DARK)

    # Two twelve-camera receiver thresholds: json_greedy from capacity_map,
    # bin_greedy inverted from the measured curve in service_model with the
    # paper's piecewise-linear rule (no extrapolation; budget 1/(N f)).
    budget_12 = 1e6 / (12 * hz)

    def _invert(cv, budget):
        n = np.asarray(cv["n"], dtype=float)
        us = np.asarray(cv["us"], dtype=float)
        if budget > us[-1]:
            return None
        i = int(np.searchsorted(us, budget))
        return float(n[i - 1] + (budget - us[i - 1])
                     * (n[i] - n[i - 1]) / (us[i] - us[i - 1]))

    thr_bin = _invert(sm["bracket"]["curves"]["bin_greedy"], budget_12)
    assert thr_bin is not None and abs(thr_bin - 199.8) < 0.1, thr_bin
    assert abs(_invert(sm["bracket"]["curves"]["json_greedy"], budget_12)
               - thr12) < 1e-6

    ax.axhline(thr12, color=fs.VERMILION, ls="-", lw=0.8, zorder=2,
               label="12-camera receiver, JSON-greedy")
    ax.axhline(thr_bin, color=fs.VERMILION, ls=(0, (4, 2)), lw=0.8, zorder=2,
               label="12-camera receiver, binary-greedy")

    # both switch points on the twelve-camera link curve; no extra label at
    # single-column width (the caption and Sec. 4.3 give 140.4 / 163.4 B)
    r_json = r_link / (12 * hz * thr12) - envelope
    r_bin = r_link / (12 * hz * thr_bin) - envelope
    for rr, thr in ((r_bin, thr_bin), (r_json, thr12)):
        ax.plot([rr], [thr], marker="o", ms=3.6, mfc="white", mec=fs.DARK,
                mew=0.8, ls="none", zorder=6)

    ax.set_yscale("log")
    ax.set_xlim(29, 196)
    ax.set_ylim(120, 3400)
    ax.set_xticks([32, 64, 96, 128, 160, 192])
    ax.xaxis.set_minor_locator(MultipleLocator(16))
    ax.set_yticks([250, 500, 1000, 2000, 3000])
    ax.set_yticklabels(["250", "500", "1000", "2000", "3000"])
    ax.set_xlabel(r"payload $r$ (bytes)")
    ax.set_ylabel("objects per camera (capacity)")
    fs.grid(ax, axis="y")
    ax.legend(loc="upper right", fontsize=6.5, labelspacing=0.18,
              handlelength=1.4, handletextpad=0.35, borderaxespad=0.15)
    fs.save(fig, os.path.join(FIG, "fig1_link_util"))

    print(f"fig1 R_link={r_link / 1e6:.2f} MB/s (no extra 0.90)")
    for n in (3, 6, 12):
        print(f"  {n:2d} cams  r=32: {caps[(n, 32.0)]:7.2f}   "
              f"r=192: {caps[(n, 192.0)]:7.2f}")
    print(f"  receiver thresholds: 6 cams {thr6:.3f}, "
          f"12 cams json {thr12:.3f}, bin_greedy {thr_bin:.3f}")
    print(f"  switches (12 cams): json r={r_json:.2f} B, "
          f"bin_greedy r={r_bin:.2f} B")


def fig2_frontier() -> None:
    """Receiver load at six cameras / 30 Hz / one core for the three variants.

    Log--log curves with the measured knots marked; the density band is a
    very faint fill rather than a block of colour.
    """
    with open(os.path.join(RES, "service_model.json"), encoding="utf-8") as f:
        sm = json.load(f)
    curves = sm["bracket"]["curves"]
    ns = np.arange(1, 301)

    fig, ax = plt.subplots(figsize=(fs.COL1, 2.00), layout="constrained")

    # column-width placement scales the whole canvas; raise the tick
    # labels so the printed size stays at or above 6 pt
    ax.tick_params(axis="both", labelsize=6.8)
    ax.axvspan(0.9, 77, color=fs.SKY, alpha=0.05, lw=0, zorder=0)
    ax.axvline(77, color=fs.SKY, lw=0.75, ls=(0, (2, 2)), zorder=1)

    for v in ("json_greedy", "bin_greedy", "bin_grid"):
        cv = curves[v]
        st = fs.IMPL[v]
        S = np.interp(ns, cv["n"], cv["us"])
        ax.plot(ns, 6 * 30 * S * 1e-6 * 100, color=st["color"], ls=st["ls"],
                lw=0.9, label=LABEL[v], zorder=3)
        ax.plot(cv["n"], 6 * 30 * np.asarray(cv["us"]) * 1e-6 * 100,
                ls="none", marker=st["marker"], ms=3.0, color=st["color"],
                zorder=4)

    ax.axhline(100, color=fs.DARK, ls=(0, (4, 2)), lw=0.75, zorder=2)
    ax.text(1.05, 112, "one core", fontsize=6.2, va="bottom", color=fs.DARK)
    ax.text(65, 170, r"$n \leq 77$ observed", fontsize=6.2, va="center",
            ha="right", color=fs.DARK)

    # baseline capacity threshold, inverted from the measured curve
    ax.plot([262.4], [100], marker="o", ms=3.6, mfc="white",
            mec=fs.VERMILION, mew=0.9, ls="none", zorder=6)
    ax.annotate("262", xy=(262.4, 100), xytext=(262.4, 128),
                ha="center", va="bottom", fontsize=6.2, color=fs.VERMILION)

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(0.9, 330)
    ax.set_ylim(0.05, 320)
    ax.xaxis.set_minor_locator(_log_minor())
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_xlabel(r"objects per camera per frame, $n$")
    ax.set_ylabel("receiver load (% of one core)")
    fs.grid(ax, axis="y")
    ax.legend(loc="lower right", fontsize=6.5, labelspacing=0.18,
              handlelength=1.4, handletextpad=0.35, borderaxespad=0.15)
    fs.save(fig, os.path.join(FIG, "fig2_binding_frontier"))


def fig3_phase_effect() -> None:
    """p99 latency normalised by the frame period, aligned vs staggered.

    Dumbbells rather than bars: the shift produced by staggering is the
    message, and the deadline is a single line.
    """
    runs = sim["runs"]
    keys = []
    for r in runs:
        k = (r["workload"], r["record_bytes"])
        if k not in keys:
            keys.append(k)
    rows = []
    for (w, rb) in keys:
        a = next(r for r in runs if r["workload"] == w
                 and r["record_bytes"] == rb and r["phase"] == "aligned")
        s = next(r for r in runs if r["workload"] == w
                 and r["record_bytes"] == rb and r["phase"] == "staggered")
        if max(a["recv_util"], s["recv_util"]) >= 1.0:
            continue          # saturated: discussed in fig4, not here
        if max(a["recv_util"], s["recv_util"]) < 0.10:
            continue          # p99/T ~ 0 at very light load
        rows.append((f"{w.split()[0]}, {rb} B",
                     a["lat_p99_ms"] / a["frame_period_ms"],
                     s["lat_p99_ms"] / s["frame_period_ms"],
                     a["deadline_miss_frac"] * 100))
    rows.sort(key=lambda r: r[1], reverse=True)

    y = np.arange(len(rows))[::-1]
    fig, ax = plt.subplots(figsize=(fs.COL2, 2.95), layout="constrained")
    for yv, (_, al, st, _miss) in zip(y, rows):
        ax.plot([st, al], [yv, yv], color="#CFCFCF", lw=1.4, zorder=1,
                solid_capstyle="round")
    ax.plot([r[1] for r in rows], y, ls="none", marker="o", ms=5.0,
            color=fs.VERMILION, zorder=3)
    ax.plot([r[2] for r in rows], y, ls="none", marker="o", ms=5.0,
            mfc="white", mec=fs.DARK, mew=1.0, zorder=3)

    ax.axvline(1.0, color=fs.DARK, ls=(0, (4, 2)), lw=0.8, zorder=0)
    for yv, (_, al, _st, miss) in zip(y, rows):
        if miss > 0:
            ax.text(al, yv + 0.20, f"{miss:.1f}% missed", ha="center",
                    va="bottom", fontsize=6.3, color=fs.VERMILION)

    handles = [
        Line2D([], [], ls="none", marker="o", ms=4.6, color=fs.VERMILION,
               label="phase-aligned"),
        Line2D([], [], ls="none", marker="o", ms=4.6, mfc="white",
               mec=fs.DARK, mew=1.0, label="phase-staggered"),
        Line2D([], [], ls=(0, (4, 2)), color=fs.DARK, lw=0.8,
               label="frame deadline (1.0)"),
    ]
    ax.legend(handles=handles, loc="lower right")

    ax.set_yticks(y)
    ax.set_yticklabels([r[0] for r in rows])
    ax.set_xlim(0, 1.62)
    ax.set_ylim(-0.35, 3.95)
    ax.set_xticks(np.arange(0, 1.5, 0.2))
    ax.set_xlabel("p99 latency / frame period")
    fs.grid(ax, axis="x", alpha=0.18)
    fs.save(fig, os.path.join(FIG, "fig3_phase_effect"))
    for yv, r in zip(y, rows):
        print(f"fig3 {r[0]:12s} aligned={r[1]:.3f} staggered={r[2]:.3f} "
              f"miss={r[3]:.1f}%")


def fig4_truncation() -> None:
    """W4: receiver utilisation and p99 latency against the per-camera cap.

    Two stacked-in-parallel panels share the cap axis, so the 100 % crossing
    and the latency cliff can be read against the same q* rule.  The
    infeasible side is a very faint wash, not a grey block.
    """
    tr = [r for r in sim["truncation"] if r["workload"].startswith("W4")]
    if not tr:
        return
    tr.sort(key=lambda r: r["cap"])
    caps = np.array([r["cap"] for r in tr], dtype=float)
    util = np.array([r["recv_util"] for r in tr]) * 100.0
    p99 = np.array([r["lat_p99_ms"] for r in tr])
    deadline = tr[0]["frame_period_ms"]
    q_star = 174.2                      # analytic inversion, as in the old plot

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(fs.COL2, 3.20), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.10)

    ax1.axhspan(100, 225, color=fs.VERMILION, alpha=0.05, lw=0, zorder=0)
    ax1.plot(caps, util, "-o", color=fs.VERMILION, lw=1.2, ms=4.0, zorder=3)
    ax1.axhline(100, color=fs.DARK, ls=(0, (4, 2)), lw=0.8, zorder=2)
    ax1.axvline(q_star, color=fs.DARK, ls=(0, (2, 2)), lw=0.8, zorder=1)
    ax1.text(18, 104, "capacity (100 %)", fontsize=6.2, color=fs.DARK,
             va="bottom")
    ax1.text(q_star - 6, 150, r"$q^\ast$ = 174", fontsize=6.4, color=fs.DARK,
             va="center", ha="right")
    ax1.set_xlim(0, 320)
    ax1.set_ylim(0, 225)
    ax1.set_xticks(np.arange(0, 301, 50))
    ax1.set_yticks(np.arange(0, 201, 50))
    ax1.set_xlabel(r"per-camera object cap $q$")
    ax1.set_ylabel("receiver utilisation (%)")
    fs.grid(ax1, axis="y")

    ax2.semilogy(caps, p99, "-s", color=fs.VERMILION, lw=1.2, ms=3.8,
                 zorder=3)
    ax2.axhline(deadline, color=fs.DARK, ls=(0, (4, 2)), lw=0.8, zorder=2)
    ax2.axvline(q_star, color=fs.DARK, ls=(0, (2, 2)), lw=0.8, zorder=1)
    ax2.text(18, deadline * 1.22, f"frame deadline ({deadline:.1f} ms)",
             fontsize=6.2, color=fs.DARK, va="bottom")
    ax2.set_xlim(0, 320)
    ax2.set_ylim(0.1, 1e5)
    ax2.set_xticks(np.arange(0, 301, 50))
    ax2.set_xlabel(r"per-camera object cap $q$")
    ax2.set_ylabel("p99 latency (ms)")
    fs.grid(ax2, axis="y")

    fs.tag(ax1, "(a)")
    fs.tag(ax2, "(b)")
    fs.save(fig, os.path.join(FIG, "fig4_truncation"))
    print("fig4 q*=", q_star, "deadline=", deadline,
          "util=", np.round(util, 2), "p99=", p99)


def fig5_real_density() -> None:
    """(a) nuScenes per-camera counts; (b) assumed per-object cost sweep."""
    npz = os.path.join(RES, "nuscenes_counts.npz")
    if not os.path.exists(npz) or not sim.get("real_cost"):
        return
    counts = np.load(npz, allow_pickle=False)["counts"]
    mean = float(counts.mean())
    p99 = float(np.percentile(counts, 99))
    cmax = int(counts.max())

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(fs.COL2, 3.20), layout="constrained",
        gridspec_kw={"width_ratios": [1.08, 1.0]})
    fig.get_layout_engine().set(w_pad=0.12)

    ax1.hist(counts, bins=np.arange(0, cmax + 2), color=fs.SKY,
             edgecolor="white", linewidth=0.2)
    for x in (mean, p99, cmax):
        ax1.axvline(x, color=fs.DARK, ls=(0, (3, 2)), lw=0.7, zorder=3)
    for x, lab, side in ((mean, f"mean {mean:.1f}", "left"),
                         (p99, f"p99 {p99:.0f}", "left"),
                         (cmax, f"max {cmax:.0f}", "right")):
        ax1.text(x + (0.7 if side == "left" else -0.7), 1.05e5, lab,
                 fontsize=6.2, ha=side, va="bottom", color="#111111")
    ax1.set_yscale("log")
    ax1.set_xlim(-1, 83)
    ax1.set_ylim(0.75, 3.0e5)
    ax1.set_xticks(np.arange(0, 81, 20))
    ax1.set_xlabel("objects per camera per frame")
    ax1.set_ylabel("camera frames")
    fs.grid(ax1, axis="y")

    cs = np.array([r["c_us"] for r in sim["real_cost"]], dtype=float)
    util = np.array([r["recv_util"] for r in sim["real_cost"]]) * 100.0
    ax2.plot(cs, util, "-o", color=fs.MAGENTA, lw=1.2, ms=3.8, mfc="white",
             mew=0.9, zorder=3)
    ax2.axhline(100, color=fs.DARK, ls=(0, (4, 2)), lw=0.8, zorder=2)
    ax2.text(cs[0] + 15, 104, "one core (100 %)", fontsize=6.2, color=fs.DARK,
             va="bottom")
    ax2.set_xlim(0, 1050)
    ax2.set_ylim(0, 132)
    ax2.set_xticks(np.arange(0, 1001, 200))
    ax2.set_yticks(np.arange(0, 126, 25))
    ax2.set_xlabel(r"assumed per-object cost $c$ ($\mu$s)")
    ax2.set_ylabel("receiver load (% of one core)")
    fs.grid(ax2, axis="y")

    fs.tag(ax1, "(a)")
    fs.tag(ax2, "(b)")
    fs.save(fig, os.path.join(FIG, "fig5_real_density"))
    print(f"fig5 counts mean={mean:.3f} p99={p99:.1f} max={cmax}")


if __name__ == "__main__":
    fig1_link_util()
    fig2_frontier()
    fig3_phase_effect()
    fig4_truncation()
    fig5_real_density()
    for n in sorted(os.listdir(FIG)):
        p = os.path.join(FIG, n)
        print(f"{n:32s} {os.path.getsize(p):9d} B")
