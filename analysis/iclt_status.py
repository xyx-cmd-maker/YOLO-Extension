# -*- coding: utf-8 -*-
"""iclt_status.py -- set the ICLT prior-publication status in the two places that
must agree: the TCE manuscript (Section I sentence + reference [28]) and the TCE
cover letter.

Why a script: the status is a fact about the world that changes once, and the two
files must never disagree. Hand-editing one and forgetting the other is exactly the
failure this prevents.

    python analysis/iclt_status.py --check        # report the current state
    python analysis/iclt_status.py prepared       # not yet submitted  (default)
    python analysis/iclt_status.py submitted      # submitted, no decision
    python analysis/iclt_status.py accepted       # accepted / presented

After changing the status, rebuild: build_conf -> build_latex -> build_2col.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUSCRIPT = ROOT / "paper" / "MANUSCRIPT.md"
LETTER = ROOT / "paper" / "COVER-LETTER-TCE.md"

# state -> (text phrase in Section I, reference [28] suffix, cover-letter phrase)
STATES = {
    "prepared": (
        "has been prepared for the 2026 IEEE Consumer Life Tech Conference (ICLT 2026) [28]",
        "in preparation for the 2026 IEEE Consumer Life Tech Conference (ICLT 2026), 2026.",
        "[prepared for / submitted to]",
    ),
    "submitted": (
        "has been submitted to the 2026 IEEE Consumer Life Tech Conference (ICLT 2026) [28]",
        "submitted to the 2026 IEEE Consumer Life Tech Conference (ICLT 2026), 2026.",
        "**submitted to**",
    ),
    "accepted": (
        "has been accepted for the 2026 IEEE Consumer Life Tech Conference (ICLT 2026) [28]",
        "in Proc. 2026 IEEE Consumer Life Tech Conf. (ICLT), 2026.",
        "**accepted for**",
    ),
}
TEXT_PAT = re.compile(r"has been (?:prepared for|submitted to|accepted for) the 2026 IEEE Consumer Life Tech Conference \(ICLT 2026\) \[28\]")
REF_PAT = re.compile(r"(?:in preparation for|submitted to) the 2026 IEEE Consumer Life Tech Conference \(ICLT 2026\), 2026\.|in Proc\. 2026 IEEE Consumer Life Tech Conf\. \(ICLT\), 2026\.")
LETTER_PAT = re.compile(r"(?:\*\*\[prepared for / submitted to\]\*\*|\[prepared for / submitted to\]|\*\*submitted to\*\*|\*\*accepted for\*\*)")


def detect(text: str) -> str:
    m = TEXT_PAT.search(text)
    if not m:
        return "unknown"
    for name, (phrase, _, _) in STATES.items():
        if m.group(0) == phrase:
            return name
    return "unknown"


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "--check"
    ms = MANUSCRIPT.read_text(encoding="utf-8")
    letter = LETTER.read_text(encoding="utf-8")
    cur = detect(ms)
    print(f"manuscript status : {cur}")
    print(f"reference [28]    : {'match' if REF_PAT.search(ms) else 'NOT FOUND'}")
    lm = LETTER_PAT.search(letter)
    print(f"cover letter      : {lm.group(0) if lm else 'NOT FOUND'}")

    if mode == "--check":
        return 0
    if mode not in STATES:
        print(f"unknown state {mode!r}; choose from {sorted(STATES)}")
        return 2

    phrase, ref_suffix, letter_phrase = STATES[mode]
    n_text = len(TEXT_PAT.findall(ms))
    n_ref = len(REF_PAT.findall(ms))
    ms_new = TEXT_PAT.sub(phrase, ms)
    ms_new = REF_PAT.sub(ref_suffix, ms_new)
    letter_new, n_letter = LETTER_PAT.subn(letter_phrase, letter, count=1)

    if n_text != 1 or n_ref != 1:
        print(f"ABORT: expected exactly one match in the manuscript, found text={n_text} ref={n_ref}")
        return 1
    MANUSCRIPT.write_text(ms_new, encoding="utf-8")
    LETTER.write_text(letter_new, encoding="utf-8")
    print(f"set status -> {mode}")
    print(f"  manuscript: {n_text} text + {n_ref} reference replacements")
    print(f"  cover letter: {n_letter} replacement")
    print("now rebuild: python analysis/build_conf.py && python analysis/build_latex.py && python analysis/build_2col.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
