#!/usr/bin/env python3
"""Re-derive the per-section copies in ``paper/`` from ``paper/MANUSCRIPT.md``.

``MANUSCRIPT.md`` is the only file the LaTeX build reads.  The ``0X-*.md``
files exist for reading convenience and have no consumer, so they drift
whenever the manuscript is edited.  This script makes them a projection of the
manuscript instead of a second source of truth: run it after any text edit.

Usage
-----
    python analysis/split_sections.py          # rewrite the copies
    python analysis/split_sections.py --check  # exit 1 if any copy is stale

The title block and the ``Declarations``/``References`` sections are not
projected; only the numbered sections plus the abstract are.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUSCRIPT = ROOT / "paper" / "MANUSCRIPT.md"
OUTDIR = ROOT / "paper"

# "1. Introduction" -> paper/01-introduction.md, etc.  Keys are the heading
# slug produced by lowercasing and hyphenating the heading text.
EXPECTED = {
    "abstract": "00-abstract.md",
    "1-introduction": "01-introduction.md",
    "2-related-work": "02-related-work.md",
    "3-system-model-and-methods": "03-methods.md",
    "4-results": "04-results.md",
    "5-discussion": "05-discussion.md",
    "6-limitations": "06-limitations.md",
    "7-conclusion": "07-conclusion.md",
}

HEADING = re.compile(r"^# (.+)$", re.M)


def slug(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def split(text: str) -> dict[str, str]:
    """Map slug -> section text, heading line included."""
    heads = [(m.start(), m.group(1)) for m in HEADING.finditer(text)]
    out: dict[str, str] = {}
    for idx, (pos, title) in enumerate(heads):
        end = heads[idx + 1][0] if idx + 1 < len(heads) else len(text)
        out[slug(title)] = text[pos:end].rstrip() + "\n"
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    check_only = "--check" in sys.argv[1:]
    sections = split(MANUSCRIPT.read_text(encoding="utf-8"))

    missing = [k for k in EXPECTED if k not in sections]
    if missing:
        print(f"headings not found in MANUSCRIPT.md: {missing}")
        return 1

    stale: list[str] = []
    for key, fname in EXPECTED.items():
        path = OUTDIR / fname
        want = sections[key]
        if path.is_file() and path.read_text(encoding="utf-8") == want:
            print(f"  same    {fname}")
            continue
        stale.append(fname)
        if check_only:
            print(f"  STALE   {fname}")
        else:
            path.write_text(want, encoding="utf-8")
            print(f"  wrote   {fname}")

    # Report sections that have no projection, so the mapping stays auditable.
    unmapped = sorted(set(sections) - set(EXPECTED))
    print(f"unprojected sections: {unmapped}")
    print(f"checked {len(EXPECTED)}   stale {len(stale)}")
    return 1 if (check_only and stale) else 0


if __name__ == "__main__":
    raise SystemExit(main())
