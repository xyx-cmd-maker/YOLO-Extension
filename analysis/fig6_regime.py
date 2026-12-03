#!/usr/bin/env python3
"""fig6_regime.py -- the boundary between the two capacity regimes, as a figure.

Panel (a): the regime map.  For each camera count the measured curve fixes the
per-camera object count at which an implementation reaches one core, so the
plane splits into three regions: below the lowest curve every implementation is
feasible, above the highest curve none is, and in between the verdict depends on
the implementation.  The observed nuScenes densities, the synthetic envelope and
the measured detector densities are placed in that plane.

Panel (b): the same boundary read as a host margin.  Load is linear in the host's
service time, so the verdict at density n survives a host R(n) = 1/rho(n) times
slower than the reference; R = 1 is the boundary itself.

Writes results/figures/fig6_regime_map.{png,pdf}

Run:  python analysis/fig6_regime.py
"""

from __future__ import annotations

import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import figstyle as fs  # noqa: E402
from regime_boundary import (  # noqa: E402
    F_HZ,
    LABEL,
    VARIANTS,
    invert,
    load_curves,
    service_at,
)

ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
os.makedirs(FIG, exist_ok=True)
fs.apply()

N_GRID = np.array([3, 4, 5, 6, 7, 8, 9, 10, 11, 12], float)
N_SMOOTH = np.linspace(3, 12, 60)


def curve_n_star(s_knots, n_cams):
    """n*(N) by the same inversion the paper uses; NaN beyond the measured range."""
    out = []
    for n_cam in n_cams:
        inv = invert(s_knots, 1e6 / (n_cam * F_HZ))
        out.append(np.nan if inv["n"] is None else inv["n"])
    return np.array(out, float)


def smooth_n_star(s_knots, n_cams):
    """Dense curve: interpolate the inverted points in log-log space."""
    pts = [(n, v) for n, v in zip(N_GRID, curve_n_star(s_knots, N_GRID)) if np.isfinite(v)]
    if len(pts) < 2:
        return np.full_like(n_cams, np.nan)
    x = np.log([p[0] for p in pts])
    y = np.log([p[1] for p in pts])
    k, b = np.polyfit(x, y, 1)
    return np.exp(k * np.log(n_cams) + b)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    curves, _per_session = load_curves()
    det = json.loads((open(os.path.join(RES, "detector_counts.json"), encoding="utf-8")).read())
    det_mean = det["summary"]["thresholds"][f"{det['meta']['primary_threshold']:.2f}"]["mean"]
    det_p99 = det["summary"]["thresholds"][f"{det['meta']['primary_threshold']:.2f}"]["p99"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(fs.COL2, 2.18))

    # ---------------- (a) regime map
    curves_n = {}
    for v in VARIANTS:
        y = smooth_n_star(curves["amd64"][v], N_SMOOTH)
        curves_n[v] = y
        ax1.plot(N_SMOOTH, y, color=fs.IMPL[v]["color"], ls=fs.IMPL[v]["ls"],
                 lw=1.2, label=LABEL[v])
        pts = curve_n_star(curves["amd64"][v], N_GRID)
        ok = np.isfinite(pts)
        ax1.plot(N_GRID[ok], pts[ok], fs.IMPL[v]["marker"], ms=3.2,
                 color=fs.IMPL[v]["color"], mec="white", mew=0.4, zorder=5)

    # decisive band: above the first failure, below the last pass
    lo = np.nanmin(np.vstack([curves_n[v] for v in VARIANTS]), axis=0)   # first to fail
    ax1.fill_between(N_SMOOTH, lo, 300, color="#9E9E9E", alpha=0.16, lw=0)

    # same boundary on the development kit, baseline only
    rdk = smooth_n_star(curves["rdk"]["json_greedy"], N_SMOOTH)
    ax1.plot(N_SMOOTH, rdk, color="#6E6E6E", ls=(0, (1.2, 1.6)), lw=0.9,
             label="baseline on dev kit")
    ax1.annotate("dev kit", (rdk[8], rdk[8]), textcoords="offset points",
                 xytext=(4, -9), fontsize=6, color="#5A5A5A")

    ax1.axhline(300, color="#6E6E6E", lw=0.6, ls=":", zorder=1)
    ax1.text(8.2, 305, "measurement ceiling (300)", fontsize=6, color="#555555", va="bottom")
    ax1.axvline(6, color="#CCCCCC", lw=0.5, zorder=0)

    # workload points at six cameras
    marks = [
        (6.2, fs.SKY, "o", "nuScenes density"),
        (30.0, fs.SKY, "o", None),
        (77.0, fs.SKY, "o", None),
        (det_mean, fs.ORANGE, "D", "detector density"),
        (det_p99, fs.ORANGE, "D", None),
    ]
    for n, c, m, lab in marks:
        ax1.plot(6, n, m, ms=4.2, color=c, mec="white", mew=0.5, zorder=6, label=lab)
    for n, lab in ((100.0, "W2"), (200.0, "W3"), (300.0, "W4")):
        n_cam = {"W2": 5, "W3": 8, "W4": 12}[lab]
        ax1.plot(n_cam, n, "d", ms=4.4, color=fs.MAGENTA, mec="white", mew=0.5, zorder=6,
                 label="design envelope" if lab == "W2" else None)
        ax1.annotate(lab, (n_cam, n), textcoords="offset points", xytext=(4, 2),
                     fontsize=6, color=fs.MAGENTA)

    ax1.set_xlim(3, 12.6)
    ax1.set_ylim(0, 330)
    ax1.set_xlabel("cameras $N$")
    ax1.set_ylabel("objects per camera $n$")
    ax1.set_xticks([3, 4, 5, 6, 8, 10, 12])
    fs.grid(ax1, "y")
    fs.tag(ax1, "(a)")
    ax1.legend(loc="lower right", ncol=2, handlelength=1.5, fontsize=5.6,
               borderaxespad=0.3, labelspacing=0.25, columnspacing=0.8)
    ax1.text(10.9, 258, "verdict depends on\nthe implementation", fontsize=6.0,
             color="#4A4A4A", ha="center", va="center")

    # ---------------- (b) host margin
    n = np.linspace(2, 300, 400)
    for v in VARIANTS:
        s = np.asarray([float(service_at(x, curves["amd64"][v])) for x in n])
        rho = 6.0 * F_HZ * s / 1e6
        ax2.semilogy(n, 1.0 / rho, color=fs.IMPL[v]["color"], ls=fs.IMPL[v]["ls"], lw=1.2)
    ax2.axhline(1.0, color="#333333", lw=0.7)
    ax2.axhline(10.0, color="#6E6E6E", lw=0.5, ls=":")
    ax2.text(4, 10.5, "10x", fontsize=6, color="#555555")

    n_base = invert(curves["amd64"]["json_greedy"], 1e6 / (6 * F_HZ))["n"]
    ax2.axvline(n_base, color=fs.VERMILION, lw=0.6, ls=":")
    ax2.annotate(f"$n^\\ast$ = {n_base:.0f}", (n_base, 0.45), textcoords="offset points",
                 xytext=(-6, 0), fontsize=6, color=fs.VERMILION, ha="right")
    for x, lab, col, dx, dy in ((6.2, "mean", fs.SKY, 3, -15), (det_mean, "det.", fs.ORANGE, 3, -16),
                                (det_p99, "det. p99", fs.ORANGE, 6, 6)):
        s = float(service_at(x, curves["amd64"]["json_greedy"]))
        r = 1.0 / (6.0 * F_HZ * s / 1e6)
        ax2.plot(x, r, "o", ms=3.2, color=col, mec="white", mew=0.4, zorder=5)
        ax2.annotate(lab, (x, r), textcoords="offset points", xytext=(dx, dy),
                     fontsize=5.8, color=col)

    ax2.set_xlim(0, 310)
    ax2.set_ylim(0.35, 600)
    ax2.set_xlabel("objects per camera $n$")
    ax2.set_ylabel("host margin $R = 1/\\rho$")
    fs.grid(ax2, "y")
    fs.tag(ax2, "(b)")

    fig.subplots_adjust(wspace=0.28)
    fs.save(fig, os.path.join(FIG, "fig6_regime_map"))
    print(f"wrote {os.path.join(FIG, 'fig6_regime_map.pdf')}")
    print(f"  boundary at six cameras: {n_base:.1f} objects/camera; detector mean {det_mean:.1f}, p99 {det_p99:.0f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
