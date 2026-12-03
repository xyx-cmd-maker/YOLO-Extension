#!/usr/bin/env python3
"""Populate results/crossref_check.json from Crossref for every DOI cited in the manuscript.

The manuscript's reference heading claims each DOI-registered entry was checked
against Crossref.  This script is the reproducible evidence for that claim: it
scrapes every ``10.xxxx/...`` token out of the related-work section, queries
``api.crossref.org/works/<doi>``, and stores title/authors/venue/volume/issue/
page/year per DOI.  A DOI that Crossref cannot resolve is reported and omitted,
so the stored record count can only be <= the cited DOI count.

Usage
-----
    python analysis/crossref_verify.py            # fetch missing, keep existing
    python analysis/crossref_verify.py --refetch  # re-query every DOI

Network required.  No third-party imports.
"""

from __future__ import annotations

import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "paper" / "MANUSCRIPT.md"
OUT = ROOT / "results" / "crossref_check.json"

# DOIs that intentionally have no Crossref record.  Empty as of 2026-12-03: the
# last hold-out, the group's own JoI article (10.3390/jimaging12120607), was
# deposited by MDPI on 2026-12-02 and now resolves, so it is fetched like any other
# entry.  The mechanism is kept so that a genuinely unindexed DOI stays an
# explicit, printed exception instead of a silent skip.
KNOWN_UNINDEXED: set[str] = set()

DOI_RE = re.compile(r"10\.\d{4,}/[^\s)\],;\"']+")
AGENT = "yolo26-extension-refcheck/1.0 (mailto:noreply@example.org)"
TIMEOUT = 30
PAUSE = 0.6


def cited_dois(text: str) -> list[str]:
    """Unique DOIs in first-appearance order, trailing punctuation stripped."""
    seen: dict[str, str] = {}
    for raw in DOI_RE.findall(text):
        doi = raw.rstrip(".").rstrip(",")
        # Crossref DOIs are case-insensitive, so dedupe on the lowercased form
        # but keep the spelling used in the manuscript for traceability.
        seen.setdefault(doi.lower(), doi)
    return list(seen.values())


TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def clean(value: str | None) -> str | None:
    """Crossref titles carry JATS/HTML markup and hard line breaks; flatten them."""
    if not value:
        return value
    return WS_RE.sub(" ", TAG_RE.sub("", value)).strip()


def fetch(doi: str) -> dict | None:
    req = urllib.request.Request(
        "https://api.crossref.org/works/" + doi,
        headers={"User-Agent": AGENT, "Accept": "application/json"},
    )
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as resp:
            msg = json.load(resp)["message"]
    except urllib.error.HTTPError as exc:
        print(f"  HTTP {exc.code}  {doi}")
        return None
    except Exception as exc:  # noqa: BLE001 - report and continue
        print(f"  {type(exc).__name__}: {exc}  {doi}")
        return None

    def first(key: str):
        val = msg.get(key)
        return val[0] if isinstance(val, list) and val else None

    authors = []
    for au in msg.get("author", []) or []:
        name = " ".join(p for p in (au.get("given"), au.get("family")) if p)
        if name:
            authors.append(name)

    issued = (msg.get("issued") or {}).get("date-parts") or [[None]]
    return {
        "title": clean(first("title")) or "",
        "authors": authors,
        "venue": clean(first("container-title")) or "",
        "volume": msg.get("volume"),
        "issue": msg.get("issue"),
        "page": msg.get("page"),
        "year": issued[0][0],
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    refetch = "--refetch" in sys.argv[1:]
    dois = cited_dois(SOURCE.read_text(encoding="utf-8"))
    if not dois:
        print(f"no DOIs found in {SOURCE}")
        return 1

    existing: dict[str, dict] = {}
    if OUT.is_file():
        existing = json.loads(OUT.read_text(encoding="utf-8"))

    records: dict[str, dict] = {}
    failures: list[str] = []
    skipped: list[str] = []
    print(f"{len(dois)} distinct DOIs cited in {SOURCE.relative_to(ROOT)}")
    for doi in dois:
        if doi.lower() in KNOWN_UNINDEXED:
            skipped.append(doi)
            print(f"  skipped  {doi}  (known unindexed at Crossref)")
            continue
        if not refetch and doi in existing:
            records[doi] = existing[doi]
            print(f"  cached   {doi}")
            continue
        rec = fetch(doi)
        if rec is None:
            failures.append(doi)
            continue
        records[doi] = rec
        print(f"  fetched  {doi}  {rec['year']}  {rec['title'][:58]}")
        time.sleep(PAUSE)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(records, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print()
    print(
        f"cited {len(dois)}   stored {len(records)}   "
        f"skipped {len(skipped)}   failed {len(failures)}"
    )
    print(f"wrote {OUT.relative_to(ROOT)}")
    for doi in skipped:
        print(f"  KNOWN-UNINDEXED  {doi}")
    for doi in failures:
        print(f"  UNRESOLVED  {doi}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
