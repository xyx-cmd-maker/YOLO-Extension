# -*- coding: utf-8 -*-
"""
Fig. 2 -- Experimental platform, IEEE Trans. Consumer Electronics (double column).

Final height is locked to 7.16 x 2.15 in (the 2.30 in build overflowed the
8-page budget in the TCE template).  Build:

    python fig2_platform.py        -> fig2_platform.pdf / .png / .svg
                                      _preview_2x.png   (600 dpi = 2x)

Layout, top to bottom
  A  rounded "receiver (per message)" envelope: decode -> parse -> 2 x 2 design
     matrix (rows = codec, columns = association); the empty cell is dashed.
  B  OUTSIDE the envelope: the dashed timing bracket (0.85 pt, 4 pt end spines)
     whose label sits in a white break in the line, with the S(n) end tag as an
     8 pt italic on a 4 % grey pill.
  C  three instrument columns: host boards (2.5 pt colour bar, primary /
     replication badges), protocol ribbon + "x 3 sessions" dimension line that
     carries the "15 s cooling" block, workload blocks.
  D  one neutral-grey flow strip; the middle stage sits on a 4 % grey pill.

Every character comes from the manuscript; no number is invented.
1 data unit == 1 inch, so the point sizes below are the printed sizes.
"""

import itertools
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

matplotlib.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman"],
    "mathtext.fontset": "stix",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "axes.linewidth": 0.0,
    "text.color": "#1A1A1A",
})

# --------------------------------------------------------------------------
# palette / type
# --------------------------------------------------------------------------
W = 7.16
H_IN = 2.15          # locked by the page budget

INK = "#1A1A1A"
MID = "#333333"
SOFT = "#4F4F4F"
FAINT = "#8A8A8A"
BLUE = "#1F6FB4"
ORANGE = "#C2571A"
BAR_GREY = "#787878"
BOX_EC = "#9C9C9C"
CARD_EC = "#C8C8C8"
STAGE_FC = "#F0F1F3"
CELL_EC = "#4A4A4A"
MISS_EC = "#C0C0C0"
BLOCK_FC = "#F6F6F7"
PILL = "#F5F5F5"           # 4 % grey
HAIR = "#DADADA"
WBARS = ("#3A3A3A", "#787878", "#A9A9A9")

FS_BODY = 7.0              # hard minimum
FS_CELL = 7.4
FS_HEAD = 8.0
FS_STRIP = 7.4
FS_SN = 8.0

M = 0.10
X0, X1 = M, W - M


def _fp(size, weight="normal"):
    from matplotlib.font_manager import FontProperties
    return FontProperties(family="Times New Roman", size=size, weight=weight)


def tw(s, size, weight="normal"):
    from matplotlib.textpath import TextPath
    plain = s.replace("$\\times$", "×").replace("$S(n)$", "S(n)")
    return TextPath((0, 0), plain, size=size, prop=_fp(size, weight)).get_extents().width / 72.0


# --------------------------------------------------------------------------
# drawing sheet (records every stroke so the QA can test text-vs-rule)
# --------------------------------------------------------------------------
class Sheet:
    def __init__(self, h_in):
        self.h = h_in
        self.fig = plt.figure(figsize=(W, h_in), dpi=300)
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(0, h_in)
        self.ax.axis("off")
        self.texts = []
        self.segs = []          # (x0, y0, x1, y1, lw_pt)
        self.cells = {}

    # ---- primitives ----------------------------------------------------
    def t(self, x, y, s, size=FS_BODY, weight="normal", color=INK, ha="left",
          va="baseline", tag="", maxw=None, box=None):
        artist = self.ax.text(x, y, s, fontsize=size, fontweight=weight, color=color,
                              ha=ha, va=va, zorder=9, fontfamily="Times New Roman")
        self.texts.append(dict(t=artist, s=s, size=size, tag=tag or s, maxw=maxw, box=box))
        return artist

    def line(self, xs, ys, color=INK, lw=0.6, ls="solid", z=6):
        self.ax.plot(xs, ys, color=color, lw=lw, linestyle=ls,
                     solid_capstyle="butt", dash_capstyle="butt", zorder=z)
        self.segs.append((min(xs), min(ys), max(xs), max(ys), lw))

    def rect(self, x, y, w, h, fc="white", ec=None, lw=0.6, ls="solid", z=4, r=0.0,
             record=True):
        if r > 0:
            p = FancyBboxPatch((x, y), w, h,
                               boxstyle=f"round,pad=0,rounding_size={r}",
                               facecolor=fc, edgecolor=ec if ec else "none",
                               linewidth=lw, linestyle=ls, zorder=z,
                               joinstyle="miter", mutation_aspect=1.0)
        else:
            p = Rectangle((x, y), w, h, facecolor=fc, edgecolor=ec if ec else "none",
                          linewidth=lw, linestyle=ls, zorder=z, joinstyle="miter")
        self.ax.add_patch(p)
        if ec and record:
            self.segs += [(x, y, x + w, y, lw), (x, y + h, x + w, y + h, lw),
                          (x, y, x, y + h, lw), (x + w, y, x + w, y + h, lw)]
        return p

    def chevron(self, x, y, s=0.05, color="#8F8F8F", lw=0.7):
        self.line([x, x + s, x], [y + s * 0.60, y, y - s * 0.60], color=color, lw=lw, z=7)

    def arrow(self, x0, y0, x1, y1, color="#5E5E5E", lw=0.6, head=5.0, z=7):
        self.ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>",
                                          mutation_scale=head, lw=lw, color=color,
                                          shrinkA=0, shrinkB=0, zorder=z))
        self.segs.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), lw))

    def pill(self, x, y, w, h, fc=PILL, r=0.03, z=8):
        self.rect(x, y, w, h, fc=fc, ec=None, r=r, z=z, record=False)


# --------------------------------------------------------------------------
# build
# --------------------------------------------------------------------------
def build(h_in=H_IN, save=True, suffix=""):
    sh = Sheet(h_in)
    H = h_in

    top_pad = 0.050
    box_top = H - top_pad
    box_h = 0.620
    box_bot = box_top - box_h

    bracket_y = box_bot - 0.085
    heads_y = 1.255
    content_top = 1.145
    content_bot = 0.380
    strip_bot, strip_h = 0.100, 0.220
    strip_top = strip_bot + strip_h
    avail = content_top - content_bot

    # ================= A. receiver envelope =============================
    sh.rect(X0, box_bot, X1 - X0, box_h, fc="white", ec=BOX_EC, lw=0.7, r=0.05, z=2)
    sh.segs += [(X0, box_bot, X1, box_bot, 0.7), (X0, box_top, X1, box_top, 0.7),
                (X0, box_bot, X0, box_top, 0.7), (X1, box_bot, X1, box_top, 0.7)]

    y_title = box_top - 0.094
    y_colh = y_title - 0.096
    cell_h = 0.175
    y_r1t = y_colh - 0.030
    y_r1b = y_r1t - cell_h
    y_r2t = y_r1b - 0.024
    y_r2b = y_r2t - cell_h

    sh.t(X0 + 0.12, y_title, "receiver (per message)", size=FS_HEAD, weight="bold",
         tag="box-title", box=(X0, box_bot, X1, box_top))

    dec_w = tw("decode", FS_CELL, "bold") + 0.12
    par_w = tw("parse", FS_CELL, "bold") + 0.12
    dec_x0 = X0 + 0.12
    par_x0 = dec_x0 + dec_w + 0.10
    for xx, wdt, lab in ((dec_x0, dec_w, "decode"), (par_x0, par_w, "parse")):
        box = (xx, y_r2b, xx + wdt, y_r1t)
        sh.rect(xx, y_r2b, wdt, y_r1t - y_r2b, fc=STAGE_FC, ec="#8C8C8C", lw=0.6, z=5)
        sh.t(xx + wdt / 2, 0.5 * (y_r2b + y_r1t), lab, size=FS_CELL, weight="bold",
             ha="center", va="center", tag="stage:" + lab, maxw=wdt - 0.05, box=box)
    ymid = 0.5 * (y_r2b + y_r1t)
    sh.chevron(dec_x0 + dec_w + 0.036, ymid, s=0.046, lw=0.75)

    # grid geometry
    g1x0, gw = 2.22, 2.28
    g2x0 = g1x0 + gw + 0.14
    lab_right = 2.14
    # parse -> grid link
    sh.arrow(par_x0 + par_w + 0.03, 0.5 * (y_r1b + y_r2t), g1x0,
             0.5 * (y_r1b + y_r2t), color="#5E5E5E", lw=0.6, head=5.0)

    sh.t(lab_right, y_title, "codec", size=FS_HEAD, weight="bold", color=BLUE,
         ha="right", tag="axis:codec")
    sh.t(0.5 * (g1x0 + g2x0 + gw), y_title, "association", size=FS_HEAD, weight="bold",
         color=ORANGE, ha="center", tag="axis:association")

    for cx, lab in ((g1x0 + gw / 2, "n×n cost matrix"), (g2x0 + gw / 2, "5 m hash, 3×3")):
        sh.t(cx, y_colh, lab, size=FS_HEAD, weight="bold", ha="center", tag="colh:" + lab)
    for yy, lab in ((y_r1t, "JSON text"), (y_r2t, "38-B layout")):
        sh.t(lab_right, yy - cell_h / 2, lab, size=FS_HEAD, weight="bold", ha="right",
             va="center", tag="rowh:" + lab)

    for cx, cy, lab, impl in ((g1x0, y_r1t, "JSON-greedy", True),
                              (g2x0, y_r1t, "not implemented", False),
                              (g1x0, y_r2t, "Binary-greedy", True),
                              (g2x0, y_r2t, "Binary-grid", True)):
        box = (cx, cy - cell_h, cx + gw, cy)
        if impl:
            p = sh.rect(cx, cy - cell_h, gw, cell_h, fc="#FCFCFC", ec=CELL_EC, lw=0.75, z=5)
            sh.t(cx + gw / 2, cy - cell_h / 2, lab, size=FS_CELL, weight="bold",
                 ha="center", va="center", tag="cell:" + lab, maxw=gw - 0.10, box=box)
        else:
            p = sh.rect(cx, cy - cell_h, gw, cell_h, fc="white", ec=MISS_EC, lw=0.55,
                        ls=(0, (2.6, 2.0)), z=5)
            sh.t(cx + gw / 2, cy - cell_h / 2, lab, size=FS_BODY, color=FAINT,
                 ha="center", va="center", tag="cell:" + lab, maxw=gw - 0.10, box=box)
        sh.cells[lab] = dict(p=p, impl=impl, box=box, lw=p.get_linewidth(),
                             ec=p.get_edgecolor(), ls=p.get_linestyle())

    # ================= B. timing bracket (outside the envelope) ==========
    bx0, bx1 = X0 + 0.12, X1 - 0.12
    cap = "median of 800 repetitions, one core pinned"
    cap_w = tw(cap, FS_BODY)
    xc = 0.5 * (bx0 + bx1)
    sh.line([bx0, xc - cap_w / 2 - 0.05], [bracket_y, bracket_y],
            color="#5A5A5A", lw=0.85, ls=(0, (2.4, 1.8)))
    sh.line([xc + cap_w / 2 + 0.05, bx1 - 0.33], [bracket_y, bracket_y],
            color="#5A5A5A", lw=0.85, ls=(0, (2.4, 1.8)))
    for xx in (bx0, bx1):
        sh.line([xx, xx], [bracket_y, bracket_y + 0.055], color="#5A5A5A", lw=0.85)
    sh.t(xc, bracket_y, cap, size=FS_BODY, color=SOFT, ha="center",
         va="center_baseline", tag="bracket-label")

    sn_w, sn_h = 0.30, 0.130
    sn_x = bx1 - 0.02 - sn_w
    sh.pill(sn_x, bracket_y - sn_h / 2, sn_w, sn_h)
    sh.t(sn_x + sn_w / 2, bracket_y, r"$S(n)$", size=FS_SN, color=INK, ha="center",
         va="center_baseline", tag="tag:S(n)")

    # ================= C. three instrument columns =======================
    # ---- Hosts ---------------------------------------------------------
    hx0, hcol_w = X0, 2.00
    hgap = 0.030
    card_h = (avail - 2 * hgap) / 3.0
    card_w = 1.70
    sh.t(hx0, heads_y, "Hosts", size=FS_HEAD, weight="bold", tag="head:Hosts")

    D1, D2 = 0.088, 0.196
    hosts = [("AMD64 reference", "24 logical cores · CPython 3.12.15", "primary", True),
             ("Arm64 cloud", "4 vCPU @ 3.0 GHz · CPython 3.12.3", "replication", False),
             ("App-class kit", "6 cores @ 2.0 GHz · PREEMPT_RT", "replication", False)]
    centers = []
    ytop = content_top
    for name, spec, badge, primary in hosts:
        y0 = ytop - card_h
        box = (hx0, y0, hx0 + card_w, ytop)
        sh.rect(hx0, y0, card_w, card_h, fc="#EDF3FA" if primary else "white",
                ec=BLUE if primary else CARD_EC, lw=0.9 if primary else 0.5, z=3)
        sh.rect(hx0, y0, 0.0347, card_h, fc=BLUE if primary else BAR_GREY, ec=None, z=4)
        sh.t(hx0 + 0.098, ytop - D1, name, size=FS_CELL, weight="bold",
             tag="host:" + name, maxw=card_w - 0.098 - 0.46, box=box)
        sh.t(hx0 + 0.098, ytop - D2, spec, size=FS_BODY, color=SOFT,
             tag="hostspec:" + spec, maxw=card_w - 0.098 - 0.045, box=box)
        sh.t(hx0 + card_w - 0.040, ytop - D1, badge, size=FS_BODY,
             color=BLUE if primary else "#6E6E6E", ha="right", tag="badge:" + badge,
             maxw=0.44, box=box)
        centers.append(0.5 * (y0 + ytop))
        ytop = y0 - hgap

    # square bracket spanning the whole board stack, label right of its top
    brace_x = hx0 + card_w + 0.082
    b_top = content_top
    b_bot = content_top - 3 * card_h - 2 * hgap
    sh.line([brace_x, brace_x], [b_bot, b_top], color="#7C7C7C", lw=0.7)
    for yy in (b_top, b_bot):
        sh.line([brace_x - 0.030, brace_x], [yy, yy], color="#7C7C7C", lw=0.7)
    sh.t(brace_x, b_top + 0.040, "× 3 hosts", size=FS_BODY, color=SOFT,
         ha="center", va="bottom", tag="annot:3 hosts")

    # ---- Protocol ------------------------------------------------------
    px0, pcol_w = 2.205, 2.25
    sh.t(px0, heads_y, "Protocol", size=FS_HEAD, weight="bold", tag="head:Protocol")
    mid_y = centers[1]
    sh.t(px0, content_top, "24 jobs reshuffled per session", size=FS_BODY, color=MID,
         tag="proto:jobs", maxw=pcol_w)

    rib_h = 0.16
    rib_y0 = mid_y - rib_h / 2
    segs = ((0.65, "50 warm-up", "#E9E9E9"), (1.52, "800 repetitions", "#FFFFFF"))
    x = px0
    for wseg, lab, fc in segs:
        box = (x, rib_y0, x + wseg, rib_y0 + rib_h)
        sh.rect(x, rib_y0, wseg, rib_h, fc=fc, ec="#6F6F6F", lw=0.6, z=5)
        sh.t(x + wseg / 2, rib_y0 + rib_h / 2, lab, size=FS_BODY, ha="center",
             va="center", tag="seg:" + lab, maxw=wseg - 0.05, box=box)
        x += wseg
    rib_w = x - px0

    x_med = px0 + 0.65 + 1.52 / 2
    sh.line([x_med, x_med], [rib_y0 + rib_h, rib_y0 + rib_h + 0.025],
            color="#6F6F6F", lw=0.6, z=6)
    sh.t(x_med, rib_y0 + rib_h + 0.040, "median", size=FS_BODY, color=SOFT,
         ha="center", va="bottom", tag="proto:median")

    # dimension line under the ribbon: "x 3 sessions" label + "15 s cooling" block
    y_dim = rib_y0 - 0.105
    dim_x0, dim_x1 = px0, px0 + rib_w
    lab_w = tw("× 3 sessions", FS_BODY)
    lab_cx = px0 + 0.60
    cool_w, cool_h = 0.56, 0.135
    cool_cx = px0 + 1.62
    sh.line([dim_x0, lab_cx - lab_w / 2 - 0.045], [y_dim, y_dim], color="#8E8E8E", lw=0.6)
    sh.line([lab_cx + lab_w / 2 + 0.045, cool_cx - cool_w / 2 - 0.02],
            [y_dim, y_dim], color="#8E8E8E", lw=0.6)
    sh.line([cool_cx + cool_w / 2 + 0.02, dim_x1], [y_dim, y_dim], color="#8E8E8E", lw=0.6)
    for xx in (dim_x0, dim_x1):
        sh.line([xx, xx], [y_dim, y_dim + 0.030], color="#8E8E8E", lw=0.6)
    sh.t(lab_cx, y_dim, "× 3 sessions", size=FS_BODY, color=SOFT, ha="center",
         va="center_baseline", tag="dim:3 sessions")
    cbox = (cool_cx - cool_w / 2, y_dim - cool_h / 2, cool_cx + cool_w / 2, y_dim + cool_h / 2)
    sh.rect(cool_cx - cool_w / 2, y_dim - cool_h / 2, cool_w, cool_h, fc="white",
            ec="#8E8E8E", lw=0.5, z=7)
    sh.t(cool_cx, y_dim, "15 s cooling", size=FS_BODY, color=MID, ha="center",
         va="center_baseline", tag="dim:15 s cooling", box=cbox, maxw=cool_w - 0.05)

    # ---- Workloads -----------------------------------------------------
    wx0 = 4.56
    wcol_w = X1 - wx0
    sh.t(wx0, heads_y, "Workloads", size=FS_HEAD, weight="bold", tag="head:Workloads")
    wgap = 0.040
    blk_h = (avail - 2 * wgap) / 3.0
    works = [("nuScenes v1.0-trainval metadata", "204,894 camera views"),
             ("VisDrone val", "548 images, one detector pass"),
             ("Synthetic envelope", "W2–W4")]
    ytop = content_top
    for i, (nm, det) in enumerate(works):
        y0 = ytop - blk_h
        box = (wx0, y0, wx0 + wcol_w, ytop)
        sh.rect(wx0, y0, wcol_w, blk_h, fc=BLOCK_FC, ec=None, z=3)
        sh.rect(wx0, y0, 0.042, blk_h, fc=WBARS[i], ec=None, z=4)
        sh.t(wx0 + 0.115, ytop - 0.082, nm, size=FS_CELL, weight="bold",
             tag="work:" + nm, maxw=wcol_w - 0.16, box=box)
        sh.t(wx0 + 0.115, ytop - 0.190, det, size=FS_BODY, color=SOFT,
             tag="workdet:" + det, maxw=wcol_w - 0.16, box=box)
        ytop = y0 - wgap

    # ================= D. neutral flow strip ============================
    sh.line([X0, X1], [strip_top, strip_top], color=HAIR, lw=0.45, z=3)
    y_strip = 0.5 * (strip_bot + strip_top) - 0.004
    cw_cell = (X1 - X0) / 3.0
    centers_x = [X0 + cw_cell * (i + 0.5) for i in range(3)]
    s1 = sh.t(centers_x[0], y_strip, "Workloads × Hosts × Receivers", size=FS_STRIP,
              color=MID, ha="center", va="center_baseline", tag="strip:1")
    s2 = sh.t(centers_x[1], y_strip, r"$S(n)$ at 8 object counts (1…300)",
              size=FS_STRIP, color=INK, ha="center", va="center_baseline", tag="strip:2")
    s3 = sh.t(centers_x[2], y_strip, "capacity inversion", size=FS_STRIP, color=MID,
              ha="center", va="center_baseline", tag="strip:3")

    sh.fig.canvas.draw()
    rd = sh.fig.canvas.get_renderer()
    ext = []
    for art in (s1, s2, s3):
        bb = art.get_window_extent(rd)
        ext.append((bb.x0 / sh.fig.dpi, bb.x1 / sh.fig.dpi))
    # 4 % grey pill behind the measured stage
    pad = 0.085
    sh.pill(ext[1][0] - pad, y_strip - 0.070, (ext[1][1] - ext[1][0]) + 2 * pad, 0.140, z=4)
    # short arrows on the two cell boundaries
    for i in (1, 2):
        bx = X0 + cw_cell * i
        sh.arrow(bx - 0.19, y_strip + 0.010, bx + 0.19, y_strip + 0.010,
                 color="#4F4F4F", lw=0.6, head=5.0)

    if save:
        sh.fig.savefig("fig2_platform" + suffix + ".pdf", format="pdf")
        sh.fig.savefig("fig2_platform" + suffix + ".png", format="png", dpi=300)
        sh.fig.savefig("fig2_platform" + suffix + ".svg", format="svg")
    return sh


# --------------------------------------------------------------------------
# QA
# --------------------------------------------------------------------------
def _lum(c):
    r, g, b = c[:3]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def qa(sh, h_in):
    fig = sh.fig
    fig.canvas.draw()
    rd = fig.canvas.get_renderer()
    for d in sh.texts:
        bb = d["t"].get_window_extent(rd)
        d.update(x0=bb.x0 / fig.dpi, x1=bb.x1 / fig.dpi,
                 y0=bb.y0 / fig.dpi, y1=bb.y1 / fig.dpi)
        d["w"] = d["x1"] - d["x0"]

    fails = []

    mn = min(sh.texts, key=lambda d: d["size"])
    if mn["size"] < 7.0 - 1e-9:
        fails.append(f"min font size {mn['size']} pt < 7.0 ({mn['tag']})")

    over = [d for d in sh.texts if d["maxw"] is not None and d["w"] > d["maxw"] + 1e-4]
    for d in over:
        fails.append(f"overflow {(d['w']-d['maxw'])*72:+.2f} pt: {d['tag'][:52]}")

    outside = []
    for d in sh.texts:
        if d["box"] is None:
            continue
        bx0, by0, bx1, by1 = d["box"]
        if (d["x0"] < bx0 + 0.004 or d["x1"] > bx1 - 0.004 or
                d["y1"] > by1 - 0.004 or d["y0"] < by0 + 0.004):
            outside.append(d)
            fails.append(f"outside frame: {d['tag'][:52]}")

    off = [d for d in sh.texts if d["x0"] < 0 or d["x1"] > W or d["y0"] < 0 or d["y1"] > h_in]
    for d in off:
        fails.append(f"off-page: {d['tag'][:52]}")

    overlaps = []
    for a, b in itertools.combinations(sh.texts, 2):
        ix = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
        iy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
        if ix > 0.008 and iy > 0.008:
            overlaps.append((a, b))
            fails.append(f"ink overlap {ix*72:.1f}x{iy*72:.1f} pt: "
                         f"{a['tag'][:32]} <> {b['tag'][:32]}")

    # NEW: no text bbox may touch any stroke (rule, bracket, card border, arrow)
    touches = []
    for d in sh.texts:
        for (sx0, sy0, sx1, sy1, lw) in sh.segs:
            h = lw / 72.0 / 2.0
            if (d["x0"] < sx1 + h and d["x1"] > sx0 - h and
                    d["y0"] < sy1 + h and d["y1"] > sy0 - h):
                touches.append((d, (sx0, sy0, sx1, sy1)))
                fails.append(f"text touches a stroke: {d['tag'][:44]}")
                break

    cells = sh.cells
    miss = cells["not implemented"]
    impl = [cells[k] for k in ("JSON-greedy", "Binary-greedy", "Binary-grid")]
    dashed = miss["ls"] not in ("solid", "-", None)
    lighter = _lum(miss["ec"]) > max(_lum(c["ec"]) for c in impl) + 0.05
    thinner = miss["lw"] < min(c["lw"] for c in impl) - 1e-9
    if not (dashed and lighter and thinner):
        fails.append(f"missing-cell weight dashed={dashed} lighter={lighter} thinner={thinner}")

    axis_cols = {d["tag"]: d["t"].get_color() for d in sh.texts if d["tag"].startswith("axis:")}
    if axis_cols.get("axis:codec", "").lower() != BLUE.lower():
        fails.append("codec axis is not blue")
    if axis_cols.get("axis:association", "").lower() != ORANGE.lower():
        fails.append("association axis is not orange")

    return dict(n=len(sh.texts), nseg=len(sh.segs), min_size=mn["size"], min_tag=mn["tag"],
                sizes=sorted({d["size"] for d in sh.texts}), overflow=len(over),
                outside=len(outside), offpage=len(off), overlap=len(overlaps),
                touch=len(touches), dashed=dashed, lighter=lighter, thinner=thinner,
                fails=fails)


def pdf_probe(path):
    raw = open(path, "rb").read()
    out = {}
    m = re.search(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", raw)
    if m:
        a, b, c, d = (float(v) for v in m.groups())
        out["w"], out["h"] = (c - a) / 72.0, (d - b) / 72.0
    out["type3"] = len(re.findall(rb"/Type3", raw))
    out["img"] = len(re.findall(rb"/Subtype\s*/Image", raw))
    out["fontfile"] = len(re.findall(rb"/FontFile2", raw))
    out["pages"] = raw.count(b"/Type /Page") + raw.count(b"/Type/Page") - \
        raw.count(b"/Type /Pages") - raw.count(b"/Type/Pages")
    return out


def main():
    sh = build(H_IN, save=True)
    r = qa(sh, H_IN)
    pdf = pdf_probe("fig2_platform.pdf")
    ok = lambda b: "PASS" if b else "FAIL"
    print(f"\n=== fig2_platform.pdf   {W:.3f} x {H_IN:.3f} in ===")
    print(f"  text runs                       : {r['n']}   strokes: {r['nseg']}")
    print(f"  font sizes (pt)                 : {', '.join(f'{s:g}' for s in r['sizes'])}")
    print(f"  smallest run                    : {r['min_size']:g} pt  [{r['min_tag'][:44]}]"
          f"   {ok(r['min_size'] >= 7.0)}")
    print(f"  text wider than its box         : {r['overflow']}   {ok(r['overflow'] == 0)}")
    print(f"  text outside owning card/cell   : {r['outside']}   {ok(r['outside'] == 0)}")
    print(f"  text outside the page           : {r['offpage']}   {ok(r['offpage'] == 0)}")
    print(f"  ink overlaps (text vs text)     : {r['overlap']}   {ok(r['overlap'] == 0)}")
    print(f"  text touching a stroke          : {r['touch']}   {ok(r['touch'] == 0)}")
    print(f"  'not implemented' cell weight    : dashed={r['dashed']} lighter={r['lighter']} "
          f"thinner={r['thinner']}   {ok(r['dashed'] and r['lighter'] and r['thinner'])}")
    print(f"  pdf page box                    : {pdf['w']:.3f} x {pdf['h']:.3f} in   "
          f"{ok(abs(pdf['w']-W) < 1e-3 and abs(pdf['h']-H_IN) < 1e-3)}")
    print(f"  pages / Type3 / images          : {pdf['pages']} / {pdf['type3']} / "
          f"{pdf['img']}   {ok(pdf['pages'] == 1 and pdf['type3'] == 0 and pdf['img'] == 0)}")
    print(f"  embedded TrueType subsets       : {pdf['fontfile']}   "
          f"{ok(pdf['fontfile'] >= 3)}")
    if r["fails"]:
        print("  FAILURES:")
        for f in r["fails"]:
            print("   -", f)
    else:
        print("  RESULT: ALL CHECKS PASS")

    # 2x preview
    sh2 = build(H_IN, save=False)
    sh2.fig.savefig("_preview_2x.png", format="png", dpi=600)
    plt.close(sh2.fig)
    print(f"\nTOTAL FAILURES: {len(r['fails'])}")
    return 0 if not r["fails"] else 1


if __name__ == "__main__":
    sys.exit(main())
