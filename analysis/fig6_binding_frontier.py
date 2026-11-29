"""fig6_binding_frontier.py — figure 6: receiver cost and feasibility frontier.

(a) measured service time S(n) for the baseline implementation, log--log,
    with the n <= 32 linear fit;
(b) cameras sustainable at 30 Hz against objects per camera for 0.5/1/2
    cores, with the observed-density band, the three synthetic workloads
    and the q* threshold that ties this panel to the truncation figure.

The right panel reads: below a core line is feasible, above it the budget
binds.  Same style module as figures.py.

Output: results/figures/fig6_binding_frontier.{png,pdf}
"""

from __future__ import annotations

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import figstyle as fs  # noqa: E402

ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
os.makedirs(FIG, exist_ok=True)

HZ = 30.0
CORES = (0.5, 1.0, 2.0)
Q_STAR = 174.2          # same analytic inversion as fig4_truncation


def main() -> None:
    with open(os.path.join(RES, "service_model.json"), encoding="utf-8") as f:
        sm = json.load(f)
    cn = np.asarray(sm["curve_n"], dtype=float)
    cu = np.asarray(sm["curve_us"], dtype=float)
    lin = sm["linear_le32"]

    ns = np.arange(1, int(cn[-1]) + 1)     # no extrapolation past n = 300
    S = np.interp(ns, cn, cu)

    fs.apply()
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(fs.COL2, 3.20), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.12)

    # ---- (a) measured cost curve -------------------------------------
    ax1.loglog(ns, S, color=fs.VERMILION, lw=1.2, zorder=3)
    ax1.loglog(cn, cu, ls="none", marker="o", ms=3.8, mfc=fs.VERMILION,
               mec=fs.VERMILION, mew=0.6, zorder=4)
    nfit = np.linspace(1, 32, 80)
    ax1.loglog(nfit, lin["a_us"] + lin["c_us_per_obj"] * nfit, "--",
               color=fs.DARK, lw=1.0, zorder=2)

    handles = [
        Line2D([], [], color=fs.VERMILION, marker="o", ms=3.8, lw=1.2,
               label="measured (json+greedy)"),
        Line2D([], [], color=fs.DARK, ls="--", lw=1.0,
               label=rf"linear fit, $n\leq32$ ($R^2$={lin['r2']:.3f})"),
    ]
    ax1.legend(handles=handles, loc="upper left")
    ax1.set_xlim(0.85, 380)
    ax1.set_ylim(10, 1.2e4)
    ax1.set_xlabel(r"objects per camera per message, $n$")
    ax1.set_ylabel(r"service time $S(n)$ ($\mu$s)")
    fs.grid(ax1, axis="y")
    fs.tag(ax1, "(a)")

    # ---- (b) feasibility frontier ------------------------------------
    ax2.axvspan(6.2, 77, color=fs.SKY, alpha=0.06, lw=0, zorder=0)
    styles = {0.5: (0, (1.0, 1.6)), 1.0: "-", 2.0: (0, (5, 2))}
    for c in CORES:
        ax2.plot(ns, c * 1e6 / (HZ * S), color=fs.DARK, ls=styles[c],
                 lw=1.0 if c != 1.0 else 1.2, zorder=2)

    # direct labels instead of a legend: one number per line
    s300 = float(np.interp(300, ns, S))
    for c in (2.0, 1.0, 0.5):
        yv = c * 1e6 / (HZ * s300)
        ax2.text(306, yv, f"{c:g} core" + ("s" if c == 2.0 else ""),
                 va="center", ha="left", fontsize=6.3, color=fs.DARK)

    # observed density: band + the six-camera operating segment
    ax2.text(8, 28.6, r"observed density ($n \leq 77$)", fontsize=6.2,
             va="top", color="#111111")
    ax2.plot([6.2, 77], [6, 6], color=fs.SKY, lw=1.8,
             solid_capstyle="butt", zorder=3)
    ax2.vlines([6.2, 77], 5.5, 6.5, color=fs.SKY, lw=1.0, zorder=3)
    ax2.text(6.2, 6.55, "nuScenes, 6 cameras", fontsize=6.1, va="bottom",
             color="#111111")

    # q* threshold: at 12 cameras only n <= q* is feasible on one core
    ax2.plot([Q_STAR], [12], marker="o", ms=4.4, mfc="white", mec=fs.DARK,
             mew=0.9, ls="none", zorder=5)
    ax2.text(Q_STAR + 2, 13.0, r"$q^\ast$ = 174", fontsize=6.3, va="bottom",
             color=fs.DARK)

    # synthetic design points
    pts = [(100, 5, "W2 $5\\times100$", "below"),
           (200, 8, "W3 $8\\times200$", "right"),
           (300, 12, "W4 $12\\times300$", "left")]
    for x, yv, lab, side in pts:
        ax2.plot([x], [yv], marker="D", ms=4.4, color=fs.MAGENTA, ls="none",
                 zorder=6)
        if side == "below":
            ax2.text(x, yv - 0.8, lab, fontsize=6.2, ha="center", va="top",
                     color="#111111")
        elif side == "right":
            ax2.text(x + 4, yv - 0.9, lab, fontsize=6.2, ha="left", va="top",
                     color="#111111")
        else:
            ax2.text(x - 4, yv + 1.6, lab, fontsize=6.2, ha="right",
                     va="bottom", color="#111111")

    ax2.set_xlim(0, 368)
    ax2.set_ylim(0, 30)
    ax2.set_xticks(np.arange(0, 301, 50))
    ax2.set_yticks(np.arange(0, 31, 5))
    ax2.set_xlabel(r"objects per camera per message, $n$")
    ax2.set_ylabel("cameras sustainable at 30 Hz")
    fs.grid(ax2, axis="y")
    fs.tag(ax2, "(b)")

    fs.save(fig, os.path.join(FIG, "fig6_binding_frontier"))

    print(f"fit a={lin['a_us']:.2f} c={lin['c_us_per_obj']:.2f} "
          f"R2={lin['r2']:.3f}")
    for n in (6.2, 30, 77, 100, 174.2, 200, 300):
        s = float(np.interp(n, ns, S))
        print(f"n={n:6.1f}  S={s:8.1f} us  1-core cams={1e6 / (HZ * s):6.2f}")


if __name__ == "__main__":
    main()
