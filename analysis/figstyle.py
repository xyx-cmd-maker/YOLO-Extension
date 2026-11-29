"""figstyle.py — shared publication style for the paper's figures.

One visual language for all six data figures:

  * Okabe--Ito colour-blind-safe palette.
  * Implementation identity is fixed across every figure:
        json_greedy -> vermilion, solid line, filled circle
        bin_greedy  -> blue, dashed line, filled square
        bin_grid    -> green, dash-dot line, filled triangle
    Nothing else uses those three hues for an implementation.
  * In panels that compare two conditions rather than implementations,
    vermilion marks the unmitigated / budget-crossing condition (192 B
    records, phase-aligned) and dark grey the reference / mitigated one.
  * Sky blue marks observed (nuScenes) data; magenta marks synthetic or
    assumed quantities (W2--W4 design points, the assumed-cost sweep).
  * Serif text (Times New Roman, falling back to DejaVu Serif), 8 pt body,
    7 pt ticks and legends, STIX math.
  * Single column 3.5 in, full width 7.16 in; 600 dpi PNG + vector PDF
    with bbox_inches="tight".
  * Light value-axis grid only, no top/right spines, inward 2.5 pt ticks.

Every figure imports this module, so the style cannot drift between them.
"""

from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt

# ---------------------------------------------------------------- palette
BLUE = "#0072B2"
BLUE_DARK = "#003F5C"   # darker shade of BLUE, for ordered same-hue ramps
VERMILION = "#D55E00"
GREEN = "#009E73"
MAGENTA = "#CC79A7"
ORANGE = "#E69F00"
SKY = "#56B4E9"
DARK = "#333333"

COL1 = 3.5   # single-column width (in)
COL2 = 7.16  # full-width / double-column width (in)

# Implementation -> (colour, line style, marker).  Fixed across figures.
IMPL = {
    "json_greedy": {
        "color": VERMILION,
        "ls": "-",
        "marker": "o",
        "label": "json+greedy (baseline)",
    },
    "bin_greedy": {
        "color": BLUE,
        "ls": (0, (5.0, 2.0)),
        "marker": "s",
        "label": "bin+greedy",
    },
    "bin_grid": {
        "color": GREEN,
        "ls": (0, (6.0, 2.0, 1.2, 2.0)),
        "marker": "^",
        "label": "bin+grid",
    },
}

GRID = dict(color="#B3B3B3", alpha=0.22, linewidth=0.4)


def apply() -> None:
    """Install the rcParams once, before any figure is created."""
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "DejaVu Serif"],
            "mathtext.fontset": "stix",
            "font.size": 8,
            "axes.labelsize": 8,
            "axes.titlesize": 8,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "legend.fontsize": 7,
            "axes.linewidth": 0.6,
            "axes.edgecolor": DARK,
            "axes.labelcolor": DARK,
            "text.color": "#111111",
            "xtick.color": DARK,
            "ytick.color": DARK,
            "xtick.direction": "in",
            "ytick.direction": "in",
            "xtick.major.size": 2.5,
            "ytick.major.size": 2.5,
            "xtick.minor.size": 1.4,
            "ytick.minor.size": 1.4,
            "xtick.major.width": 0.6,
            "ytick.major.width": 0.6,
            "xtick.minor.width": 0.5,
            "ytick.minor.width": 0.5,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": False,
            "grid.color": GRID["color"],
            "grid.alpha": GRID["alpha"],
            "grid.linewidth": GRID["linewidth"],
            "lines.linewidth": 1.2,
            "lines.markersize": 4.0,
            "lines.markeredgewidth": 0.6,
            "lines.solid_capstyle": "round",
            "legend.frameon": False,
            "legend.handlelength": 1.8,
            "legend.handletextpad": 0.45,
            "legend.labelspacing": 0.28,
            "legend.borderaxespad": 0.25,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.02,
            "savefig.dpi": 600,
            "figure.facecolor": "white",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )


def grid(ax, axis: str = "y", alpha: float = 0.22) -> None:
    """Light grid on the value axis only."""
    ax.grid(axis=axis, color=GRID["color"], alpha=alpha,
            linewidth=GRID["linewidth"])
    ax.set_axisbelow(True)


def tag(ax, text: str) -> None:
    """Panel tag such as (a); the paper caption carries the title."""
    ax.text(0.005, 1.015, text, transform=ax.transAxes, fontsize=8,
            ha="left", va="bottom", color="#111111")


def save(fig, base: str) -> None:
    """600 dpi PNG for review + vector PDF for the build."""
    fig.savefig(base + ".png", dpi=600, bbox_inches="tight", pad_inches=0.02)
    fig.savefig(base + ".pdf", bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
