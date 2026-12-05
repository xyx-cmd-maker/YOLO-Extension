#!/usr/bin/env python3
"""TCE 8-page versions of Fig. 3 (cost) and Fig. 4 (regime).

Reuses the measured JSONs through analysis/regime_boundary.py; writes only
this directory:

    results/figures/tce/fig3_cost.{pdf,png}      7.16 x 2.6 in, 1x2 panels
    results/figures/tce/fig4_regime.{pdf,png}    7.16 x 2.6 in, 1x2 panels

No benchmark is re-run and nothing under results/figures/ is touched.

Panel (a) of Fig. 3 is the measured S(n) on the reference host, log--log,
with the n<=32 linear fit and the n>=32 log-log exponents.  Panel (b) is the
six-camera, 30 Hz receiver load with the 100 % capacity line and the
262.4 +/- 1.1 objects crossing.  Fig. 4(a) is the regime map (identical data
as the 18-page fig6_regime_map, re-laid out); Fig. 4(b) reads the same curves
as a host margin R = 1/rho.

Run:  python results/figures/tce/make_tce_figs.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                       # .../results/figures/tce -> repo
sys.path.insert(0, str(ROOT / "analysis"))
import figstyle as fs  # noqa: E402
from regime_boundary import (  # noqa: E402
    F_HZ,
    KNOTS,
    LABEL,
    VARIANTS,
    global_gamma,
    invert,
    load_curves,
    service_at,
)

RES = ROOT / "results"
OUT = HERE
N_CAM = 6.0


def _save(fig, name: str) -> None:
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight",
                pad_inches=0.02)
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    print("wrote", OUT / f"{name}.pdf", OUT / f"{name}.png")


def _data():
    curves, _ = load_curves()
    sm = json.loads((RES / "service_model.json").read_text(encoding="utf-8"))
    det = json.loads((RES / "detector_counts.json").read_text(encoding="utf-8"))
    key = f"{det['meta']['primary_threshold']:.2f}"
    det_p99 = float(det["summary"]["thresholds"][key]["p99"])
    rb = json.loads((RES / "regime_boundary.json").read_text(encoding="utf-8"))
    half = float(rb["resolution"]["6"]["json_greedy"]["dn_total_T5"])
    return curves, sm, det_p99, half


def fig3(curves, sm, half: float) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(fs.COL2, 2.2),
                                   layout="constrained")
    fig.get_layout_engine().set(w_pad=0.06)

    # ---------------- (a) measured service time
    n_fine = np.linspace(1.0, 300.0, 400)
    handles = []
    for v in VARIANTS:
        st = fs.IMPL[v]
        s = curves["amd64"][v]
        ax1.loglog(n_fine, service_at(n_fine, s), color=st["color"],
                   ls=st["ls"], lw=1.2, zorder=3)
        ax1.loglog(KNOTS, s, ls="none", marker=st["marker"], ms=3.2,
                   color=st["color"], mfc=st["color"], mec="white", mew=0.4,
                   zorder=4)
        handles.append(Line2D([], [], color=st["color"], ls=st["ls"],
                              marker=st["marker"], ms=3.2, lw=1.2,
                              label=LABEL[v]))

    lin = sm["linear_le32"]
    nfit = np.linspace(1.0, 32.0, 60)
    ax1.loglog(nfit, lin["a_us"] + lin["c_us_per_obj"] * nfit,
               color="#9A9A9A", ls=(0, (2.0, 2.0)), lw=0.8, zorder=2)
    handles.append(Line2D([], [], color="#9A9A9A", ls=(0, (2.0, 2.0)),
                          lw=0.8, label=r"$n\leq32$ linear fit"))

    g = [global_gamma(curves["amd64"][v]) for v in VARIANTS]
    ax1.text(16, 5.2,
             rf"$\gamma_{{n\geq32}}$: {g[0]:.2f} / {g[1]:.2f} / {g[2]:.2f}",
             fontsize=7, va="bottom", color=fs.DARK)
    ax1.set_xlim(0.85, 340)
    ax1.set_ylim(4, 1.2e4)
    ax1.set_xlabel(r"objects per message $n$")
    ax1.set_ylabel(r"median service time ($\mu$s)")
    ax1.legend(handles=handles, loc="upper left", fontsize=7,
               labelspacing=0.18, handlelength=1.6, borderaxespad=0.25)
    fs.grid(ax1, "y", alpha=0.15)
    fs.tag(ax1, "(a)")

    # ---------------- (b) receiver load
    nn = np.linspace(1.0, 300.0, 400)
    ax2.axvspan(0, 77, color=fs.SKY, alpha=0.07, lw=0, zorder=0)
    for v in VARIANTS:
        st = fs.IMPL[v]
        s = curves["amd64"][v]
        ax2.plot(nn, N_CAM * F_HZ * service_at(nn, s) / 1e6 * 100.0,
                 color=st["color"], ls=st["ls"], lw=1.2, zorder=3)
        ax2.plot(KNOTS, N_CAM * F_HZ * s / 1e6 * 100.0, ls="none",
                 marker=st["marker"], ms=3.0, color=st["color"],
                 mfc=st["color"], mec="white", mew=0.4, zorder=4)

    ax2.axhline(100, color=fs.DARK, ls=(0, (4, 2)), lw=0.7, zorder=2)
    ax2.text(4, 103, "capacity", fontsize=7, va="bottom", color=fs.DARK)
    ax2.text(2, 120, r"observed, $n\leq77$", fontsize=7,
             ha="left", va="center", color=fs.DARK)

    n_star = invert(curves["amd64"]["json_greedy"],
                    1e6 / (N_CAM * F_HZ))["n"]
    ax2.plot([n_star], [100], marker="o", ms=4.0, mfc="white",
             mec=fs.DARK, mew=0.9, ls="none", zorder=6)
    ax2.annotate(rf"{n_star:.1f} $\pm$ {half:.1f}",
                 xy=(n_star, 100), xytext=(n_star - 16, 109),
                 ha="right", va="bottom", fontsize=7, color=fs.DARK,
                 arrowprops=dict(arrowstyle="-", lw=0.5, color=fs.DARK))

    ax2.set_xlim(0, 300)
    ax2.set_ylim(0, 130)
    ax2.set_xticks(range(0, 301, 50))
    ax2.set_yticks([0, 25, 50, 75, 100, 125])
    ax2.set_xlabel(r"objects per camera $n$")
    ax2.set_ylabel("receiver load (% of one core)")
    fs.grid(ax2, "y", alpha=0.15)
    fs.tag(ax2, "(b)")
    _save(fig, "fig3_cost")


def _smooth_boundary(s, n_smooth):
    grid = np.array([3, 4, 5, 6, 7, 8, 9, 10, 11, 12], float)
    pts = []
    for nc in grid:
        inv = invert(s, 1e6 / (nc * F_HZ))
        if inv["n"] is not None:
            pts.append((nc, inv["n"]))
    if len(pts) < 2:
        return np.full_like(n_smooth, np.nan), pts
    x = np.log([p[0] for p in pts])
    y = np.log([p[1] for p in pts])
    k, b = np.polyfit(x, y, 1)
    return np.exp(k * np.log(n_smooth) + b), pts


def fig4(curves, det_p99: float) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(fs.COL2, 2.2),
                                   layout="constrained")
    fig.get_layout_engine().set(w_pad=0.06)

    # ---------------- (a) regime map
    n_smooth = np.linspace(3.0, 12.0, 80)
    sm_json, pts_json = _smooth_boundary(curves["amd64"]["json_greedy"],
                                         n_smooth)
    sm_bin, pts_bin = _smooth_boundary(curves["amd64"]["bin_greedy"],
                                       n_smooth)
    lo = np.nanmin(np.vstack([sm_json, sm_bin]), axis=0)
    ax1.fill_between(n_smooth, lo, 300, color="#9E9E9E", alpha=0.10,
                     lw=0, zorder=0)

    for v, sm, pts in (("json_greedy", sm_json, pts_json),
                       ("bin_greedy", sm_bin, pts_bin)):
        st = fs.IMPL[v]
        ax1.plot(n_smooth, sm, color=st["color"], ls=st["ls"], lw=1.2,
                 zorder=3)
        ax1.plot([p[0] for p in pts], [p[1] for p in pts], ls="none",
                 marker=st["marker"], ms=3.2, color=st["color"],
                 mfc="white", mew=0.6, zorder=5)

    ax1.axhline(300, color="#6E6E6E", lw=0.7, ls=(0, (1.0, 1.6)), zorder=1)

    # nuScenes density interval and the detector p99
    ax1.vlines(N_CAM, 6.2, 77, color=fs.SKY, lw=2.0, zorder=4)
    for y in (6.2, 77):
        ax1.plot([N_CAM - 0.15, N_CAM + 0.15], [y, y], color=fs.SKY,
                 lw=1.0, zorder=4)
    ax1.text(N_CAM + 0.22, 42, "nuScenes", fontsize=7, color=fs.DARK,
             va="center")
    ax1.plot([N_CAM], [det_p99], marker="D", ms=4.0, color=fs.ORANGE,
             mec="white", mew=0.5, zorder=6)
    ax1.text(N_CAM + 0.22, det_p99 - 4, "detector", fontsize=7,
             color=fs.DARK, va="top")

    # synthetic design envelope
    for x, y, lab, xy, ha in ((5, 100, "W2", (4.72, 94), "right"),
                              (8, 200, "W3", (8, 190), "center"),
                              (12, 300, "W4", (11.72, 291), "right")):
        ax1.plot([x], [y], marker="D", ms=4.0, color=fs.MAGENTA,
                 mec="white", mew=0.5, zorder=6)
        ax1.text(*xy, lab, fontsize=7, color=fs.DARK, ha=ha, va="top")

    ax1.text(9.6, 282, "verdict depends on\nthe implementation",
             fontsize=7, color="#4A4A4A", ha="center", va="center")
    ax1.text(12.45, 327, "binary-grid: > 300", fontsize=7, color=fs.GREEN,
             ha="right", va="top")

    handles = [
        Line2D([], [], color=fs.IMPL[v]["color"], ls=fs.IMPL[v]["ls"],
               lw=1.2, label=LABEL[v]) for v in VARIANTS
    ]
    handles += [
        Line2D([], [], color=fs.SKY, lw=2.0, label="nuScenes density"),
        Line2D([], [], color=fs.ORANGE, marker="D", ms=4.0, ls="none",
               label="detector p99"),
        Line2D([], [], color=fs.MAGENTA, marker="D", ms=4.0, ls="none",
               label="design envelope"),
    ]
    ax1.legend(handles=handles, loc="lower right", fontsize=7,
               labelspacing=0.18, handlelength=1.4, borderaxespad=0.25)

    ax1.set_xlim(3, 12.6)
    ax1.set_ylim(0, 330)
    ax1.set_xticks([3, 4, 5, 6, 8, 10, 12])
    ax1.set_yticks(range(0, 301, 50))
    ax1.set_xlabel(r"cameras $N$")
    ax1.set_ylabel(r"objects per camera $n$")
    fs.grid(ax1, "y", alpha=0.15)
    fs.tag(ax1, "(a)")

    # ---------------- (b) host margin
    nn = np.linspace(2.0, 300.0, 400)
    keep = KNOTS >= 4
    for v in VARIANTS:
        st = fs.IMPL[v]
        s = curves["amd64"][v]
        rho = N_CAM * F_HZ * service_at(nn, s) / 1e6
        ax2.semilogy(nn, 1.0 / rho, color=st["color"], ls=st["ls"], lw=1.2,
                     zorder=3)
        ax2.semilogy(KNOTS[keep],
                     1.0 / (N_CAM * F_HZ * s[keep] / 1e6), ls="none",
                     marker=st["marker"], ms=2.8, color=st["color"],
                     mfc="white", mew=0.5, zorder=4)

    ax2.axhline(1.0, color=fs.DARK, lw=0.7, zorder=2)
    ax2.axhline(10.0, color="#6E6E6E", lw=0.6, ls=(0, (1.0, 1.6)), zorder=2)
    ax2.text(4, 1.08, "R = 1", fontsize=7, va="bottom", color=fs.DARK)
    ax2.text(4, 10.8, "R = 10", fontsize=7, va="bottom", color="#444444")

    q = invert(curves["amd64"]["json_greedy"], 1e6 / (N_CAM * F_HZ))["n"]
    ax2.axvline(q, color=fs.DARK, lw=0.6, ls=(0, (2.0, 2.0)), zorder=1)
    ax2.text(q - 4, 450, rf"$n^\ast$ = {q:.0f}", fontsize=7, ha="right",
             va="top", color=fs.DARK)

    ax2.set_xlim(0, 300)
    ax2.set_ylim(0.35, 600)
    ax2.set_xticks(range(0, 301, 50))
    ax2.set_yticks([1, 10, 100])
    ax2.set_yticklabels(["1", "10", "100"])
    ax2.set_xlabel(r"objects per camera $n$")
    ax2.set_ylabel(r"host margin $R = 1/\rho$")
    fs.grid(ax2, "y", alpha=0.15)
    fs.tag(ax2, "(b)")
    _save(fig, "fig4_regime")


def main() -> int:
    fs.apply()
    curves, sm, det_p99, half = _data()
    fig3(curves, sm, half)
    fig4(curves, det_p99)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
