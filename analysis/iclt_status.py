# -*- coding: utf-8 -*-
"""iclt_status.py -- keep the ICLT prior-publication status in the three places
that must agree: the TCE manuscript (Section I sentence + reference [28]) and
the TCE cover letter.

Four states, following the IEEE Reference Guide (V 3.28.2025):

    1. prepared   not submitted                 -> `unpublished` / `unpublished manuscript`
    2. submitted  submitted, no decision        -> `submitted for publication`
    3. accepted   accepted, not yet published   -> `to be published`
    4. published  proceedings published         -> `in Proc. ..., pp. ..., doi: ...`

`in Proc.` is NOT an acceptance form.  The published state requires real page
numbers; a DOI is included only when the publisher has assigned one, and the
script never synthesizes a DOI.  This is the No.18 fix: the old three-state
script promoted an acceptance e-mail straight to a full proceedings entry.

    python analysis/iclt_status.py --check
    python analysis/iclt_status.py --test
    python analysis/iclt_status.py prepared
    python analysis/iclt_status.py submitted
    python analysis/iclt_status.py accepted
    python analysis/iclt_status.py published --pages 1-8 [--doi 10.1109/ICLT.2026.1234567]

After changing the status, rebuild: build_conf -> build_latex -> build_2col.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUSCRIPT = ROOT / "paper" / "MANUSCRIPT.md"
LETTER = ROOT / "paper" / "COVER-LETTER-TCE.md"

_CONF = "the 2026 IEEE Consumer Life Tech Conference"

# state -> the three exact strings this script owns
STATES = {
    "prepared": {
        "text": f"has been prepared for {_CONF} (ICLT 2026) [28]",
        "ref": "unpublished manuscript, 2026.",
        "letter": f"has been **[prepared for / submitted to]** {_CONF} (ICLT 2026)",
    },
    "submitted": {
        "text": f"has been submitted to {_CONF} (ICLT 2026) [28]",
        "ref": "submitted for publication, 2026.",
        "letter": f"has been **submitted to** {_CONF} (ICLT 2026)",
    },
    "accepted": {
        "text": f"has been accepted for {_CONF} (ICLT 2026) [28]",
        "ref": "to be published, 2026.",
        "letter": f"has been **accepted for** {_CONF} (ICLT 2026)",
    },
    "published": {
        "text": f"has been published in the proceedings of {_CONF} (ICLT 2026) [28]",
        # pages are required; the DOI is appended only when assigned
        "ref_template_doi": (
            "in Proc. 2026 IEEE Consumer Life Tech Conf. (ICLT), 2026, "
            "pp. {pages}, doi: {doi}."
        ),
        "ref_template_nodoi": (
            "in Proc. 2026 IEEE Consumer Life Tech Conf. (ICLT), 2026, "
            "pp. {pages}."
        ),
        "letter": f"has been **published in the proceedings of** {_CONF} (ICLT 2026)",
    },
}

TEXT_PAT = re.compile(
    rf"has been (?:prepared for|submitted to|accepted for|published in the proceedings of) "
    rf"{re.escape(_CONF)} \(ICLT 2026\) \[28\]"
)
REF_PAT = re.compile(
    r"(?:unpublished manuscript|submitted for publication|to be published), 2026\.|"
    r"in Proc\. 2026 IEEE Consumer Life Tech Conf\. \(ICLT\), 2026, "
    r"pp\. \d+\s*[–-]\s*\d+(?:, doi: 10\.1109/[^\s]+)?\."
)
# Anchored to the sentence, not the status table: the table row for the same
# state also contains "**submitted to**", so an unanchored pattern would match
# twice and could edit the wrong occurrence.
LETTER_PAT = re.compile(
    r"has been (?:\*\*\[prepared for / submitted to\]\*\*|\[prepared for / submitted to\]|"
    r"\*\*submitted to\*\*|\*\*accepted for\*\*|\*\*published in the proceedings of\*\*) "
    r"the 2026 IEEE\s+Consumer Life Tech Conference \(ICLT 2026\)"
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def detect_state(text: str) -> str:
    m = TEXT_PAT.search(text)
    if not m:
        return "unknown"
    return next((k for k, v in STATES.items() if m.group(0) == v["text"]), "unknown")


def detect_ref(text: str) -> str:
    m = REF_PAT.search(text)
    if not m:
        return "unknown"
    s = m.group(0)
    for name, spec in STATES.items():
        if name == "published":
            if s.startswith("in Proc."):
                return "published"
        elif s == spec["ref"]:
            return name
    return "unknown"


def detect_letter(letter: str) -> str:
    m = LETTER_PAT.search(letter)
    if not m:
        return "unknown"
    s = _norm(m.group(0))
    return next((k for k, v in STATES.items() if s == _norm(v["letter"])), "unknown")


def _validate_pages_doi(pages: str | None, doi: str | None) -> tuple[str, str | None]:
    if not pages:
        raise ValueError("state 'published' requires --pages (the proceedings entry cannot be invented)")
    if not re.fullmatch(r"\d+\s*[–-]\s*\d+", pages):
        raise ValueError(f"pages must be a range such as 1-8, got {pages!r}")
    doi = doi.strip() if doi else None
    if doi is not None and not re.fullmatch(r"10\.1109/[^\s]+", doi):
        raise ValueError(f"doi must be an IEEE DOI such as 10.1109/ICLT.2026.1234567, got {doi!r}")
    return pages, doi


def apply_state(ms: str, letter: str, mode: str, pages: str | None = None,
                doi: str | None = None) -> tuple[str, str, dict[str, int]]:
    """Return (new_manuscript, new_letter, match_counts).  Pure; no file I/O."""
    if mode not in STATES:
        raise ValueError(f"unknown state {mode!r}; choose from {sorted(STATES)}")
    spec = STATES[mode]
    if mode == "published":
        pages, doi = _validate_pages_doi(pages, doi)
        if doi is None:
            ref = spec["ref_template_nodoi"].format(pages=pages)
        else:
            ref = spec["ref_template_doi"].format(pages=pages, doi=doi)
    else:
        ref = spec["ref"]

    n_text = len(TEXT_PAT.findall(ms))
    n_ref = len(REF_PAT.findall(ms))
    n_letter = len(LETTER_PAT.findall(letter))
    if (n_text, n_ref, n_letter) != (1, 1, 1):
        raise ValueError(
            f"expected exactly one match in each place, found text={n_text} ref={n_ref} letter={n_letter}"
        )

    ms_new = TEXT_PAT.sub(spec["text"], ms)
    ms_new = REF_PAT.sub(ref, ms_new)
    letter_new = LETTER_PAT.sub(spec["letter"], letter, count=1)

    # post-condition: all three detect as the target, and no stale sibling string survives
    got = (detect_state(ms_new), detect_ref(ms_new), detect_letter(letter_new))
    if got != (mode, mode, mode):
        raise RuntimeError(f"post-write mismatch: expected {(mode, mode, mode)}, got {got}")
    for other, ospec in STATES.items():
        if other == mode:
            continue
        if ospec["text"] in ms_new:
            raise RuntimeError(f"stale Section I text for {other!r}")
        if "ref" in ospec and ospec["ref"] in ms_new:
            raise RuntimeError(f"stale reference form for {other!r}")
        if ospec["letter"] in letter_new:
            raise RuntimeError(f"stale cover-letter wording for {other!r}")
    return ms_new, letter_new, {"text": n_text, "ref": n_ref, "letter": n_letter}


def self_test() -> int:
    ms0 = MANUSCRIPT.read_text(encoding="utf-8")
    letter0 = LETTER.read_text(encoding="utf-8")
    assert (detect_state(ms0), detect_ref(ms0), detect_letter(letter0)) == ("prepared", "prepared", "prepared")
    assert len(LETTER_PAT.findall(letter0)) == 1, "the status table must not match the letter pattern"

    pages, doi = "1-8", "10.1109/TEST.2026.0000000"  # synthetic test fixture only
    ms, letter = ms0, letter0
    for state in ("prepared", "submitted", "accepted", "published", "prepared"):
        ms, letter, counts = apply_state(ms, letter, state, pages=pages, doi=doi)
        assert (detect_state(ms), detect_ref(ms), detect_letter(letter)) == (state, state, state), state
        assert (len(TEXT_PAT.findall(ms)), len(REF_PAT.findall(ms)), len(LETTER_PAT.findall(letter))) == (1, 1, 1), state
        print(f"  {state:9s} ref={REF_PAT.search(ms).group(0)!r}  matches={counts}")

    # Published without a DOI: pages are mandatory, the DOI is optional.
    ms, letter, counts = apply_state(ms0, letter0, "published", pages="1-8", doi=None)
    ref_nodoi = REF_PAT.search(ms).group(0)
    assert ref_nodoi.endswith("pp. 1-8.") and "doi:" not in ref_nodoi, ref_nodoi
    assert (detect_state(ms), detect_ref(ms), detect_letter(letter)) == ("published", "published", "published")
    print(f"  published without DOI: ref={ref_nodoi!r}  matches={counts}")
    ms, letter, counts = apply_state(ms, letter, "prepared")
    assert (detect_state(ms), detect_ref(ms), detect_letter(letter)) == ("prepared", "prepared", "prepared")

    try:
        apply_state(ms0, letter0, "published")
    except ValueError as exc:
        print(f"  published without pages correctly refused: {exc}")
    else:
        raise AssertionError("published without pages was accepted")
    print("SELF-TEST PASS (forward and reverse, four states, DOI optional)")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("state", nargs="?", choices=sorted(STATES),
                    help="target state: prepared | submitted | accepted | published")
    ap.add_argument("--check", action="store_true", help="report the current state (default)")
    ap.add_argument("--test", action="store_true", help="run the four-state self-test")
    ap.add_argument("--pages", help="published state only: page range, e.g. 1-8 (required)")
    ap.add_argument("--doi", help="published state only: publisher-assigned IEEE DOI (optional; omit if not assigned)")
    ap.add_argument("--dry-run", action="store_true", help="do not write; print the result")
    args = ap.parse_args(argv[1:])

    if args.test:
        return self_test()

    ms = MANUSCRIPT.read_text(encoding="utf-8")
    letter = LETTER.read_text(encoding="utf-8")
    cur = (detect_state(ms), detect_ref(ms), detect_letter(letter))
    print(f"manuscript status : {cur[0]}")
    print(f"reference [28]    : {REF_PAT.search(ms).group(0) if REF_PAT.search(ms) else 'NOT FOUND'}")
    print(f"cover letter      : {LETTER_PAT.search(letter).group(0) if LETTER_PAT.search(letter) else 'NOT FOUND'}")

    if args.check or args.state is None:
        if len(set(cur)) != 1 or "unknown" in cur:
            print(f"MISMATCH: text={cur[0]} ref={cur[1]} letter={cur[2]}")
            return 1
        return 0

    try:
        ms_new, letter_new, counts = apply_state(ms, letter, args.state,
                                                 pages=args.pages, doi=args.doi)
    except (ValueError, RuntimeError) as exc:
        print(f"ABORT: {exc}")
        return 2

    if args.dry_run:
        print(f"dry-run: would set status -> {args.state}; matches={counts}")
        return 0

    tmp_ms = MANUSCRIPT.with_suffix(".md.tmp")
    tmp_letter = LETTER.with_suffix(".md.tmp")
    tmp_ms.write_text(ms_new, encoding="utf-8", newline="\n")
    tmp_letter.write_text(letter_new, encoding="utf-8", newline="\n")
    # verify the staged files before replacing the originals
    assert detect_state(tmp_ms.read_text(encoding="utf-8")) == args.state
    assert detect_ref(tmp_ms.read_text(encoding="utf-8")) == args.state
    assert detect_letter(tmp_letter.read_text(encoding="utf-8")) == args.state
    os.replace(tmp_ms, MANUSCRIPT)
    os.replace(tmp_letter, LETTER)
    print(f"set status -> {args.state}")
    print(f"  manuscript: {counts['text']} text + {counts['ref']} reference replacements")
    print(f"  cover letter: {counts['letter']} replacement")
    print("now rebuild: python analysis/build_conf.py && python analysis/build_latex.py && python analysis/build_2col.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
