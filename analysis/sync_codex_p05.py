#!/usr/bin/env python3
"""Apply the writing-side fixes from CODEX-REVIEW-EVIDENCE-PACK-05.

Three P0 items and two P1 items touch prose only:

  P0-ABSTRACT-BOUND   the abstract stated a link bound broader than the
                      estimator behind it (Codex 2.2 / Q2).
  P0-TABLE-ESTIMAND   the wire-bytes table labelled a per-camera p99 proxy as
                      "p99 keyframe", and gave JSON bytes as a single constant
                      (Codex 2.4 / 2.5).
  P0-TABLE-ORDER      the wire-bytes table is typeset before the receiver-load
                      table, so Markdown "4.4" became LaTeX "VII"; the two
                      numbers are swapped here so source order matches output.
  P1-CITATIONS        three citation contexts were judged WEAK by the citation
                      reviewer (refs [5], [15], [17]).
  P1-SN-ANCHOR        four S(n) anchor values at the two-regime discussion, so
                      the reader sees numbers before the full table in 4.2.

Every replacement asserts that its source string occurs exactly once, so a
re-run fails loudly instead of silently double-applying.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MS = ROOT / "paper" / "MANUSCRIPT.md"

# (label, old, new) applied in order; every old must occur exactly once.
EDITS = [
    (
        "P0-ABSTRACT-BOUND",
        "the receiver stays below four percent of one core and the link below ten percent of 100BASE-T1,",
        "the receiver stays below 3.7% of one core and, in the 32/192 B link-model sweep, "
        "the joint link load stays below 10%;",
    ),
    (
        "P0-ABSTRACT-BOUND-2",
        "At the densities the dataset contains, the receiver stays below 3.7%",
        "At the observed joint six-camera keyframes, the receiver stays below 3.7%",
    ),
    (
        "P1-CITATION-5",
        "and tunes resolution against latency [5].",
        "and selects image partitions and an execution plan under a latency budget [5].",
    ),
    (
        "P1-CITATION-15-17",
        "The closest systems reason about object-level messages between cameras and a fusion point: "
        "cross-camera collaboration with inspection order and workload distribution [14], "
        "three-tier cross-camera resource management with model adaptation [15], "
        "bandwidth-aware selection for connected-vehicle cooperative perception [16], "
        "and multi-camera detection characterised on embedded platforms [17]. "
        "These systems establish that object-level cross-camera traffic is a real system concern "
        "and that implementations differ in cost.",
        "The closest systems reason about object-level messages between cameras and a fusion point: "
        "cross-camera collaboration with inspection order and workload distribution [14], "
        "and bandwidth-aware selection for connected-vehicle cooperative perception [16]. "
        "Two further works are adjacent but not object-level: cross-camera resource management that "
        "operates on video streams rather than on object lists [15], and an embedded multi-camera "
        "detection benchmark that characterises throughput without a fusion-message interface [17]. "
        "These systems establish that cross-camera traffic is a real system concern and that "
        "implementations differ in cost.",
    ),
    (
        "P0-TABLE-ESTIMAND-header",
        "| Per-object bytes | mean keyframe ($n$ = 6.2, 6 cam.) | p99 keyframe ($n$ = 30) | W4 (12 cam., $n$ = 300) |",
        "| Per-object bytes | mean keyframe ($n$ = 6.2, 6 cam.) | "
        "single-camera p99 proxy ($n$ = 30, replicated x6) | W4 (12 cam., $n$ = 300) |",
    ),
    (
        "P0-TABLE-ESTIMAND-row",
        "| JSON, 241 B/object (225 measured + 16 envelope) |",
        "| JSON, ~241 B/object at large $n$ (225 measured + 16 envelope) |",
    ),
    (
        "P0-TABLE-ESTIMAND-caption",
        "The last two rows are the model sweep of Table 4.3, shown here for comparison.**",
        "The last two rows are the model sweep of Table 4.4, shown here for comparison. "
        "The middle column is a proxy: it replicates the single-camera 99th-percentile count across "
        "six cameras, and it is not the joint keyframe p99, which is 117 objects per frame "
        "(Table 4.4).**",
    ),
    (
        "P1-SN-ANCHOR",
        "Two regimes emerge in the measured curve, which Table 4.1 reports in full in Section IV-B.",
        "Two regimes emerge in the measured curve, which Table 4.1 reports in full in Section IV-B. "
        "The baseline costs 14.8, 97.7, 483.2 and 6,740.8 us at $n$ = 1, 16, 64 and 300.",
    ),
]

# Table 3 order fix: swap the two hand-written table numbers only.
SWAP = ("Table 4.3", "Table 4.4")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    text = MS.read_text(encoding="utf-8")

    for label, old, new in EDITS:
        count = text.count(old)
        if count != 1:
            print(f"FAIL {label}: {count} occurrences (expected 1)")
            return 1
        text = text.replace(old, new)
        print(f"  ok {label}")

    # Swap table numbers via a placeholder so the two replaces cannot collide.
    n43 = text.count(SWAP[0])
    n44 = text.count(SWAP[1])
    text = text.replace(SWAP[0], "\x00T43\x00").replace(SWAP[1], "\x00T44\x00")
    text = text.replace("\x00T43\x00", SWAP[1]).replace("\x00T44\x00", SWAP[0])
    print(f"  ok P0-TABLE-ORDER: swapped {n43} x '{SWAP[0]}' with {n44} x '{SWAP[1]}'")

    MS.write_text(text, encoding="utf-8")
    print(f"\nwrote {MS.relative_to(ROOT)}  ({len(text)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
