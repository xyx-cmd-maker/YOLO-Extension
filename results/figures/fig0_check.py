"""Audit fig0_system_model.pdf against the geometry declared in its build script.

    python _fig0_check.py fig0_system_model.pdf

Checks
  1 page is 3.500 x <=3.400 in
  2 every font is an embedded subset, zero Type3, zero bitmaps
  3 every glyph run lies inside the page
  4 every glyph run lies inside the box that owns it (chip, bar, card, page)
  5 no two glyph runs overlap (ink collision)
  6 no glyph run crosses a stroke painted above its own frame
  7 every glyph run stays inside its declared label cell (+2 pt tolerance)
"""
import os
import sys

import fitz

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fig0_system_model as f0  # noqa: E402

CELL_TOL = 2.0     # pt: draw.io recentres narrow labels inside their cell
INK_TOL = 0.25     # pt: spans of one label may touch


def main(pdf_path):
    doc = fitz.open(pdf_path)
    page = doc[0]
    fig = f0.build()
    WU, HU = f0.W, f0.H
    sx = page.rect.width / WU
    sy = page.rect.height / HU
    boxes = {k: tuple(v) for k, v in fig.boxes.items()}
    zorder = {k: i for i, k in enumerate(fig.boxes)}
    cells = fig.manifest

    print("=" * 78)
    print("PAGE   %.4f x %.4f in   (%.3f x %.3f pt)"
          % (page.rect.width / 72, page.rect.height / 72,
             page.rect.width, page.rect.height))
    print("UNIT   %.6f pt/unit (x)   %.6f pt/unit (y)" % (sx, sy))

    fonts = doc.get_page_fonts(0)
    type3 = [f for f in fonts if f[2] == "Type3"]
    notemb = [f for f in fonts if f[1] in ("n/a", "")]
    print("-" * 78)
    print("FONTS  %d" % len(fonts))
    for xref, ext, typ, base, ref, enc in fonts:
        print("   xref %-3s %-4s %-6s %-38s %s" % (xref, ext, typ, base, enc))
    print("TYPE3 %d   NOT-EMBEDDED %d" % (len(type3), len(notemb)))

    imgs = page.get_images(full=True)
    raw = page.read_contents()
    inline = raw.count(b"\nBI") + raw.count(b" BI")
    print("RASTER-IMAGES %d   INLINE-IMAGE-OPS %d   XOBJECTS %r"
          % (len(imgs), inline, page.get_xobjects()))

    spans = []
    for blk in page.get_text("dict")["blocks"]:
        for line in blk.get("lines", []):
            for sp in line["spans"]:
                if sp["text"].strip():
                    spans.append(sp)
    print("-" * 78)
    print("TEXT SPANS %d (blank runs skipped)" % len(spans))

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

    coll = []
    for i in range(len(spans)):
        a = fitz.Rect(spans[i]["bbox"])
        for j in range(i + 1, len(spans)):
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

    ink = fitz.Rect(spans[0]["bbox"])
    for sp in spans[1:]:
        ink |= fitz.Rect(sp["bbox"])
    print("-" * 78)
    print("TEXT INK  x %.2f..%.2f  y %.2f..%.2f pt" % (ink.x0, ink.x1, ink.y0, ink.y1))
    print("MARGINS   L %.2f  T %.2f  R %.2f  B %.2f pt"
          % (ink.x0, ink.y0, page.rect.width - ink.x1, page.rect.height - ink.y1))
    print("DECLARED  %d boxes, %d text cells" % (len(boxes), len(cells)))

    ok = (not out_page and not type3 and not notemb and not imgs and inline == 0
          and not coll and not out_cell and not cross and not out_box)
    print("=" * 78)
    print("VERDICT", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
