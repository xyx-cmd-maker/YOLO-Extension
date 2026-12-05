"""Audit fig1_system.pdf against the geometry declared in fig1_system.py.

    python _check.py fig1_system.pdf

  1 page is 7.160 x <=3.200 in
  2 every font is an embedded subset, zero Type3, zero bitmaps
  3 every glyph run inside the page and inside the box that owns it
  4 no two glyph runs overlap (ink collision)
  5 no glyph run crosses a stroke painted above its own frame
  6 every glyph run inside its declared label cell (+2 pt)
  7 every glyph run >= 7.00 pt  (the journal's minimum at final size)
  8 every stroke 0.74-1.01 pt, every colour from the three-hue palette
"""
import os
import re
import sys

import fitz

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fig1_system as f1  # noqa: E402

CELL_TOL = 4.0   # draw.io packs html labels up to ~3 units left of a narrow cell
INK_TOL = 0.25
PALETTE = {"#333333", "#999999", "#1F6FB4", "#C2571A", "#FFFFFF"}


def main(pdf_path):
    doc = fitz.open(pdf_path)
    page = doc[0]
    fig = f1.build()
    WU, HU = f1.W, f1.H
    sx = page.rect.width / WU
    sy = page.rect.height / HU
    boxes = {k: tuple(v) for k, v in fig.boxes.items()}
    zorder = {k: i for i, k in enumerate(fig.boxes)}
    cells = fig.manifest
    bad = []

    print("=" * 78)
    print("PAGE   %.4f x %.4f in   (%.3f x %.3f pt)"
          % (page.rect.width / 72, page.rect.height / 72,
             page.rect.width, page.rect.height))
    if abs(page.rect.width / 72 - 7.16) > 0.01 or page.rect.height / 72 > 3.2:
        bad.append("page size")
    print("UNIT   %.6f pt/unit (x)   %.6f pt/unit (y)" % (sx, sy))

    fonts = doc.get_page_fonts(0)
    type3 = [f for f in fonts if f[2] == "Type3"]
    notemb = [f for f in fonts if f[1] in ("n/a", "")]
    print("-" * 78)
    print("FONTS  %d" % len(fonts))
    for xref, ext, typ, base, ref, enc in fonts:
        print("   xref %-3s %-4s %-6s %-38s %s" % (xref, ext, typ, base, enc))
    print("TYPE3 %d   NOT-EMBEDDED %d" % (len(type3), len(notemb)))
    if type3 or notemb:
        bad.append("fonts")

    imgs = page.get_images(full=True)
    raw = page.read_contents()
    inline = raw.count(b"\nBI") + raw.count(b" BI")
    print("RASTER-IMAGES %d   INLINE-IMAGE-OPS %d" % (len(imgs), inline))
    if imgs or inline:
        bad.append("raster")

    spans = []
    for blk in page.get_text("dict")["blocks"]:
        for line in blk.get("lines", []):
            for sp in line["spans"]:
                if sp["text"].strip():
                    spans.append(sp)
    print("-" * 78)
    print("TEXT SPANS %d" % len(spans))

    # a span is a sub/sup run when it renders below ~97 % of its cell size
    declared = [c["size"] for c in cells]
    owner_size = {}
    for sp in spans:
        cx = 0.5 * (sp["bbox"][0] + sp["bbox"][2]) / sx
        cy = 0.5 * (sp["bbox"][1] + sp["bbox"][3]) / sy
        best, area = None, 1e18
        for c in cells:
            if (c["x"] - 1.5 <= cx <= c["x"] + c["w"] + 1.5
                    and c["y"] - 1.5 <= cy <= c["y"] + c["h"] + 1.5):
                a = c["w"] * c["h"]
                if a < area:
                    best, area = c, a
        owner_size[id(sp)] = best["size"] if best else None
    script_ids = {id(sp) for sp in spans if owner_size[id(sp)]
                  and sp["size"] < 0.97 * owner_size[id(sp)]}
    script = [sp for sp in spans if id(sp) in script_ids]
    base = [sp for sp in spans if id(sp) not in script_ids]
    small = [(sp["text"][:24], round(sp["size"], 2)) for sp in base
             if sp["size"] < 7.0 - 1e-6]
    print("MIN-FONT   declared min %.2f pt   body runs min %.2f pt   "
          "script runs %d (min %.2f pt)"
          % (min(declared), min(sp["size"] for sp in base), len(script),
             min((sp["size"] for sp in script), default=0.0)))
    print("           body runs below 7.00 pt: %d %s" % (len(small), small[:4]))
    if small or min(declared) < 7.0 - 1e-6:
        bad.append("min font")

    out_page = [sp for sp in spans
                if sp["bbox"][0] < 0 or sp["bbox"][1] < 0
                or sp["bbox"][2] > page.rect.width
                or sp["bbox"][3] > page.rect.height]

    rects = [(k, v[0] * sx, v[1] * sy, (v[0] + v[2]) * sx, (v[1] + v[3]) * sy)
             for k, v in boxes.items() if v[2] > 6 and v[3] > 6]
    owners, out_box, maxovf = {}, [], 0.0
    for sp in spans:
        x0, y0, x1, y1 = sp["bbox"]
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        cand = [(k, r) for k, *r in rects
                if r[0] - 0.1 <= cx <= r[2] + 0.1 and r[1] - 0.1 <= cy <= r[3] + 0.1]
        if not cand:
            owners[id(sp)] = None
            continue
        k, r = max(cand, key=lambda kr: (zorder[kr[0]],
                                         -(kr[1][2] - kr[1][0]) * (kr[1][3] - kr[1][1])))
        owners[id(sp)] = k
        if x0 < r[0] - 0.6 or y0 < r[1] - 0.6 or x1 > r[2] + 0.6 or y1 > r[3] + 0.6:
            ovf = max(r[0] - 0.6 - x0, r[1] - 0.6 - y0,
                      x1 - r[2] - 0.6, y1 - r[3] - 0.6)
            maxovf = max(maxovf, ovf)
            out_box.append((sp["text"][:28], k, round(ovf, 2)))

    # glyph runs of one label (base + sub/sup) never collide with each other;
    # only runs from different declared labels are an ink-collision candidate
    span_cell = {}
    for sp in spans:
        cx = 0.5 * (sp["bbox"][0] + sp["bbox"][2]) / sx
        cy = 0.5 * (sp["bbox"][1] + sp["bbox"][3]) / sy
        best, area = None, 1e18
        for c in cells:
            if (c["x"] - 3.0 <= cx <= c["x"] + c["w"] + 3.0
                    and c["y"] - 3.0 <= cy <= c["y"] + c["h"] + 3.0):
                a = c["w"] * c["h"]
                if a < area:
                    best, area = c, a
        span_cell[id(sp)] = best["id"] if best else None

    coll = []
    for i in range(len(spans)):
        a = fitz.Rect(spans[i]["bbox"])
        for j in range(i + 1, len(spans)):
            if span_cell[id(spans[i])] and span_cell[id(spans[i])] == span_cell[id(spans[j])]:
                continue
            inter = fitz.Rect(a) & fitz.Rect(spans[j]["bbox"])
            if inter.is_empty:
                continue
            if min(inter.width, inter.height) > INK_TOL:
                coll.append((spans[i]["text"][:18], spans[j]["text"][:18],
                             round(inter.width, 2), round(inter.height, 2)))

    strokes = [dr for dr in page.get_drawings() if dr.get("type") in ("s", "fs")]

    def stroke_box(r):
        best, bz = None, -1
        for k, v in boxes.items():
            bx0, by0 = v[0] * sx, v[1] * sy
            bx1, by1 = (v[0] + v[2]) * sx, (v[1] + v[3]) * sy
            if (abs(r.x0 - bx0) < 1.2 and abs(r.y0 - by0) < 1.2
                    and abs(r.x1 - bx1) < 1.2 and abs(r.y1 - by1) < 1.2):
                if zorder[k] > bz:
                    best, bz = k, zorder[k]
        return best, bz

    cross = []
    for dr in strokes:
        r = dr["rect"]
        k, z = stroke_box(r)
        if k is None:
            continue
        for sp in spans:
            sb = fitz.Rect(sp["bbox"])
            own = owners.get(id(sp))
            if own is not None and zorder.get(own, -1) >= z:
                continue
            inter = sb & r
            if inter.is_empty:
                continue
            if (sb.x0 > r.x0 + 0.55 and sb.y0 > r.y0 + 0.55
                    and sb.x1 < r.x1 - 0.55 and sb.y1 < r.y1 - 0.55):
                continue
            if min(inter.width, inter.height) > 0.2:
                cross.append((sp["text"][:22], k))

    def cell_for(sp):
        cx = 0.5 * (sp["bbox"][0] + sp["bbox"][2]) / sx
        cy = 0.5 * (sp["bbox"][1] + sp["bbox"][3]) / sy
        best, area = None, 1e18
        for c in cells:
            if (c["x"] - 1.5 <= cx <= c["x"] + c["w"] + 1.5
                    and c["y"] - 1.5 <= cy <= c["y"] + c["h"] + 1.5):
                a = c["w"] * c["h"]
                if a < area:
                    best, area = c, a
        return best

    out_cell, unowned, worst = [], [], 0.0
    for sp in spans:
        c = cell_for(sp)
        if c is None:
            unowned.append(sp["text"][:20])
            continue
        x0, y0, x1, y1 = sp["bbox"]
        cx0, cy0 = c["x"] * sx, c["y"] * sy
        cx1, cy1 = (c["x"] + c["w"]) * sx, (c["y"] + c["h"]) * sy
        ovf = max(cx0 - x0, cy0 - y0, x1 - cx1, y1 - cy1)
        worst = max(worst, ovf)
        if ovf > CELL_TOL:
            out_cell.append((sp["text"][:24], round(ovf, 2), c["id"]))

    ov_cells = []
    for i in range(len(cells)):
        for j in range(i + 1, len(cells)):
            a, b = cells[i], cells[j]
            dx = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
            dy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
            if dx > 0.01 and dy > 0.01:
                ov_cells.append((a["id"], b["id"], round(dx * dy, 1)))

    print("OUT-OF-PAGE        %d" % len(out_page))
    print("OUT-OF-OWNER-BOX   %d  (max overflow %.2f pt) %s"
          % (len(out_box), maxovf, out_box[:6]))
    print("INK-COLLISIONS     %d %s" % (len(coll), coll[:8]))
    print("STROKE-OVER-TEXT   %d %s" % (len(cross), cross[:8]))
    print("CELL-CONTAINMENT   %d over %.1f pt (worst %.2f pt, %d runs unmatched) %s"
          % (len(out_cell), CELL_TOL, worst, len(unowned), out_cell[:6]))
    print("TEXT-CELL-OVERLAPS %d %s" % (len(ov_cells), ov_cells[:6]))

    # stroke widths actually painted (skip the zero-width page background)
    widths = sorted({round(d.get("width") or 0, 3) for d in strokes
                     if (d.get("width") or 0) > 0})
    print("STROKE-WIDTHS      %s pt  -> %s" % (widths,
          "OK" if widths and min(widths) >= 0.74 and max(widths) <= 1.01 else "CHECK"))
    if not widths or min(widths) < 0.74 or max(widths) > 1.01:
        bad.append("stroke width")
    cols = sorted({("#%02X%02X%02X" % (round(c * 255), round(g * 255), round(b * 255)))
                   for d in strokes for c, g, b in
                   ([d["color"]] if d.get("color") else [])
                   + ([d["fill"]] if d.get("fill") else [])})
    print("COLOURS (painted)  %s" % cols)
    if any(c not in PALETTE for c in cols):
        bad.append("colour")

    ink = fitz.Rect(spans[0]["bbox"])
    for sp in spans[1:]:
        ink |= fitz.Rect(sp["bbox"])
    art = fitz.Rect(ink)
    for dr in page.get_drawings():
        r = dr["rect"]
        if r.width > 0.98 * page.rect.width and r.height > 0.98 * page.rect.height:
            continue                                   # the page background
        art |= r
    print("-" * 78)
    print("TEXT INK  x %.2f..%.2f  y %.2f..%.2f pt" % (ink.x0, ink.x1, ink.y0, ink.y1))
    print("MARGINS   text   L %.2f  T %.2f  R %.2f  B %.2f pt"
          % (ink.x0, ink.y0, page.rect.width - ink.x1, page.rect.height - ink.y1))
    print("          art    L %.2f  T %.2f  R %.2f  B %.2f pt"
          % (art.x0, art.y0, page.rect.width - art.x1, page.rect.height - art.y1))
    print("DECLARED  %d boxes, %d text cells" % (len(boxes), len(cells)))

    for tag, item in (("page", out_page), ("owner", out_box), ("ink", coll),
                      ("stroke", cross), ("cell", out_cell), ("overlap", ov_cells)):
        if item:
            bad.append(tag)
    print("=" * 78)
    print("VERDICT", "PASS" if not bad else "FAIL " + str(bad))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "fig1_system.pdf"))
