# -*- coding: utf-8 -*-
"""citation_gate.py - resolve every DOI cited in paper/MANUSCRIPT.md.

Why this exists: reference [18] once carried a DOI that had been extrapolated from
the journal's numbering scheme rather than read off the accepted proof
(``10.3390/jimaging12120607``). On 2026-11-29 that identifier was not registered -
the handle API answered ``responseCode 100`` and Crossref answered 404 - so the
entry was temporarily recast as "in press" plus a Preprints.org DOI. MDPI deposited
the record on 2026-12-02, the identifier now resolves in both registries, and the
entry cites the published article again. The gate exists because the manuscript's
own ``results/crossref_check.json`` never contained the identifier, so nothing
failed while it was wrong: "every cited DOI resolves" is now a checked property
instead of an assumption.

    python analysis/citation_gate.py            # human-readable report
    python analysis/citation_gate.py --json     # machine-readable

Exit code 0 only if every DOI resolves. Entries with no DOI (books, standards,
in-press items) are listed separately and are not failures.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "paper" / "MANUSCRIPT.md"
OUT = ROOT / "results" / "citation_gate.json"

# a reference entry starts with "[n]"; the entry runs to the next "[n+1]"
ENTRY = re.compile(r"^\[(\d+)\]\s(.*)$", re.MULTILINE)
DOI = re.compile(r"\b10\.\d{4,9}/[^\s,;\]\")]+")
ARXIV = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5})", re.IGNORECASE)
UA = {"User-Agent": "dsh-citation-gate/1.0"}


def entries(text: str) -> list[tuple[int, str]]:
    refs_at = text.find("\n# References")
    body = text[refs_at:] if refs_at >= 0 else text
    starts = list(ENTRY.finditer(body))
    out = []
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(body)
        out.append((int(m.group(1)), body[m.start() : end].strip()))
    return out


def resolve(doi: str) -> tuple[str, str]:
    """Resolve through the DOI handle system: it is the registry of registry, so a
    handle registered by DataCite, Crossref or a direct registrant all answer.

    Returns (status, detail) with status in {"ok", "not_found", "network"}. The
    three are kept apart on purpose: a flaky TLS session must not read as a
    missing DOI, and a missing DOI must not read as a network problem.
    """
    url = "https://doi.org/api/handles/" + urllib.parse.quote(doi)
    last = ""
    for _ in (1, 2):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=UA), timeout=25
            ) as r:
                payload = json.load(r)
            code = payload.get("responseCode")
            if code == 1:
                target = ""
                for v in payload.get("values", []):
                    if v.get("type") == "URL":
                        target = v.get("data", {}).get("value", "")
                        break
                return "ok", target
            return "not_found", f"handle responseCode={code}"
        except Exception as exc:  # noqa: BLE001 - classify, do not crash
            last = f"{type(exc).__name__}: {exc}"
    return "network", last


def resolve_arxiv(aid: str) -> tuple[bool, str]:
    """arXiv entries carry an identifier, not a DOI. Ask the arXiv API and return
    the paper's own title so the caller can eyeball it against the entry.

    export.arxiv.org answers 403 to some networks (observed 2026-12-02 on this
    host, for http and https alike, with and without a User-Agent).  Every arXiv
    identifier also has a DataCite DOI of the form 10.48550/arxiv.<id>, so that
    is used as a second channel rather than reporting a transport failure as an
    unresolved citation.  A reviewer with no arXiv access can therefore still
    verify these three entries.
    """
    url = "http://export.arxiv.org/api/query?id_list=" + aid
    api_note = ""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            text = r.read().decode("utf-8", "replace")
        m = re.search(r"<entry>.*?<title>(.*?)</title>", text, re.DOTALL)
        if m:
            return True, re.sub(r"\s+", " ", m.group(1)).strip() + "  [via arXiv API]"
        api_note = "no <entry> in the arXiv response"
    except Exception as exc:  # noqa: BLE001 - classify, do not crash
        api_note = f"{type(exc).__name__}: {exc}"

    doi = "10.48550/arxiv." + aid
    try:
        with urllib.request.urlopen(
            urllib.request.Request("https://api.datacite.org/dois/" + doi, headers=UA), timeout=30
        ) as r:
            meta = json.load(r)
        title = meta["data"]["attributes"]["titles"][0]["title"]
        return True, f"{title}  [via DataCite {doi}; arXiv API: {api_note}]"
    except Exception as exc:  # noqa: BLE001
        return False, f"arXiv API: {api_note} | DataCite {doi}: {type(exc).__name__}: {exc}"


def main() -> int:
    text = SOURCE.read_text(encoding="utf-8")
    ents = entries(text)
    rows, no_doi, bad, net, ax = [], [], [], [], []
    for num, entry in ents:
        dois = DOI.findall(entry)
        aid = ARXIV.search(entry)
        if aid:
            ok, detail = resolve_arxiv(aid.group(1))
            ax.append({"ref": num, "arxiv": aid.group(1), "resolves": ok, "title": detail})
            if not ok:
                bad.append((num, "arXiv:" + aid.group(1), detail))
        if not dois:
            no_doi.append((num, entry.split(",")[0][:80]))
            continue
        for doi in dois:
            doi = doi.rstrip(".")
            status, detail = resolve(doi)
            rows.append({"ref": num, "doi": doi, "status": status, "detail": detail})
            if status == "not_found":
                bad.append((num, doi, detail))
            elif status == "network":
                net.append((num, doi, detail))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(
            {"source": str(SOURCE.relative_to(ROOT)), "checked": rows,
             "arxiv": ax,
             "no_doi": [{"ref": n, "entry": e} for n, e in no_doi]},
            indent=1, ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    if "--json" in sys.argv:
        print(OUT.read_text(encoding="utf-8"))
    else:
        print(f"references parsed : {len(ents)}")
        print(f"with a DOI        : {len(rows)}")
        print(f"resolved          : {sum(1 for r in rows if r['status'] == 'ok')}/{len(rows)}")
        print(f"arXiv ids checked : {sum(1 for r in ax if r['resolves'])}/{len(ax)}")
        for r in ax:
            print(f"   arXiv:{r['arxiv']:<12} -> {r['title'][:88]}")
        print(f"without an id     : {len(no_doi)}")
        for n, e in no_doi:
            print(f"   [{n}] {e}")
        if bad:
            print("\nUNRESOLVED (lookup failed: neither the DOI nor the arXiv id resolved)")
            for n, doi, why in bad:
                print(f"   [{n}] {doi}  <- {why}")
        if net:
            print("\nUNVERIFIED (network error; retry before submission)")
            for n, doi, why in net:
                print(f"   [{n}] {doi}  <- {why}")
        verdict = "FAIL" if bad else ("INCONCLUSIVE" if net else "PASS")
        print("\nresult: " + verdict)
    return 1 if bad else (2 if net else 0)


if __name__ == "__main__":
    sys.exit(main())
