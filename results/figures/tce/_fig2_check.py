# -*- coding: utf-8 -*-
"""
Programmatic audit of Fig. 2 (fig2_platform.*), height locked to 2.15 in.

    python _fig2_check.py

Checks
  1  page box == 7.160 x 2.150 in
  2  one page, zero Type-3 fonts, zero raster images, >= 3 embedded TrueType subsets
  3  every text run wider than its allotted box         -> 0
  4  every text run outside the card / cell that owns it -> 0
  5  every text run outside the page                    -> 0
  6  ink collisions between text runs                   -> 0
  7  every text bbox clear of every stroke (rule, bracket, card border, arrow) -> 0
  8  every text run >= 7.00 pt (journal minimum at final size)
  9  2x2 matrix: the empty slot must be dashed, lighter and thinner than the
     three implemented slots
 10  palette: codec = #1F6FB4, association = #C2571A

`_check.py` in this folder belongs to fig1_system and is not touched here.
"""

import sys

import matplotlib.pyplot as plt

import fig2_platform as F


def main():
    sh = F.build(F.H_IN, save=False)
    pdf = F.pdf_probe("fig2_platform.pdf")
    r = F.qa(sh, F.H_IN)
    ok = lambda b: "PASS" if b else "FAIL"

    rows = [
        ("page box  %.3f x %.3f in" % (pdf["w"], pdf["h"]),
         abs(pdf["w"] - F.W) < 1e-3 and abs(pdf["h"] - F.H_IN) < 1e-3),
        ("pages %d / Type3 %d / images %d" % (pdf["pages"], pdf["type3"], pdf["img"]),
         pdf["pages"] == 1 and pdf["type3"] == 0 and pdf["img"] == 0),
        ("embedded TrueType subsets %d" % pdf["fontfile"], pdf["fontfile"] >= 3),
        ("text wider than its box      %d" % r["overflow"], r["overflow"] == 0),
        ("text outside its card/cell   %d" % r["outside"], r["outside"] == 0),
        ("text outside the page        %d" % r["offpage"], r["offpage"] == 0),
        ("ink collisions text-vs-text  %d" % r["overlap"], r["overlap"] == 0),
        ("text bbox crossing a stroke  %d  (of %d strokes)" % (r["touch"], r["nseg"]),
         r["touch"] == 0),
        ("smallest run %.2f pt" % r["min_size"], r["min_size"] >= 7.0 - 1e-9),
        ("empty slot dashed/lighter/thinner  %s/%s/%s"
         % (r["dashed"], r["lighter"], r["thinner"]),
         r["dashed"] and r["lighter"] and r["thinner"]),
    ]

    print(f"\n=== fig2_platform.pdf   ({F.W:.3f} x {F.H_IN:.3f} in) ===")
    for label, good in rows:
        print(f"  {label:<48s} {ok(good)}")
    print(f"  text runs {r['n']} / strokes {r['nseg']}")
    if r["fails"]:
        print("  details:")
        for f in r["fails"]:
            print("   -", f)

    sizes = {}
    for d in sh.texts:
        sizes.setdefault(d["size"], []).append(d["tag"])
    print("  font-size census (every run):")
    for s in sorted(sizes):
        tags = sizes[s]
        sample = ", ".join(tags[:3]) + (" ..." if len(tags) > 3 else "")
        print(f"    {s:>4.1f} pt  x{len(tags):<2d}  {sample[:76]}")

    plt.close(sh.fig)
    print(f"\nTOTAL FAILURES: {len(r['fails'])}")
    return 0 if not r["fails"] else 1


if __name__ == "__main__":
    sys.exit(main())
