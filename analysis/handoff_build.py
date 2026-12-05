# -*- coding: utf-8 -*-
"""handoff_build.py -- build, generate documentation for, seal, zip and cold-start
verify the Codex handoff package.

    python analysis/handoff_build.py            # full run
    python analysis/handoff_build.py --no-zip   # skip the archive

Why this exists: the earlier builder (audit/_handoff2.py) kept README.md and
REPRODUCE.md from the previous package, so their quoted hashes could go stale, and
it hard-coded HANDOFF-01. This script regenerates both documents from the files it
just copied, so a quoted hash cannot disagree with the sealed manifest, and it
finishes by verifying the package from a clean copy.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\Deepseek Harness\yolo\yolo26-detection\yolo26-detection扩展")
PKG = ROOT / "codex" / "HANDOFF-37-TCE-ICLT-2026-12-05"
SUPERSEDES = "HANDOFF-36-TCE-ICLT-2026-12-05"
PY = sys.executable

PAPER_FILES = [
    "MANUSCRIPT.md", "CONFERENCE.md",
    "00-abstract.md", "01-introduction.md", "02-related-work.md", "03-methods.md",
    "04-results.md", "05-discussion.md", "06-limitations.md", "07-conclusion.md",
    "COVER-LETTER-TCE.md", "SUBMIT-CHECKLIST.md",
    "DEFENSIVE-WRITING-AUDIT.md", "TCE-VENUE-RULES.md",
    "FIGURE-CLAIM-AUDIT.md",
]
LATEX_FILES = [
    "main.tex", "main2col.tex", "main_conf.tex", "body.tex", "body2col.tex",
    "main.pdf", "main2col.pdf", "main_conf.pdf",
    "main2col.aux", "main_conf.aux", "main.aux",
]
ANALYSIS_FILES = [
    "build_latex.py", "build_2col.py", "build_conf.py", "check_manifest.py",
    "derive_fields.py", "figures.py", "figstyle.py", "fig6_binding_frontier.py",
    "crossref_verify.py", "ref_audit.py", "split_sections.py", "citation_gate.py",
    "phrase_gate.py",
    "similarity_audit.py", "iclt_status.py",
    "microbench_receiver.py", "microbench_receiver_v2.py", "microbench_receiver_c.py",
    "cbench_receiver.c", "arm_vs_amd64.py", "capacity_map.py", "gateway_sim.py",
    "fit_service_model.py", "wire_bytes.py", "scaling_sensitivity.py", "seed_sweep.py",
    "nuscenes_trace.py", "nuscenes_joint.py", "joint_per_variant.py",
    "check_projection.py", "audit_projection_multiplicity.py",
    # Round 23: the boundary analysis, the detector workload, and Fig. 6's source
    "regime_boundary.py", "detector_workload.py", "fig6_regime.py",
    # Round 24: the conditioning of the inversion, and the measured mini-rig workload
    "capacity_leverage.py", "nuscenes_mini_detector.py", "nuscenes_class_gap.py",
]
RESULT_EXCLUDE = {"joi_proof_text.txt", "_simcache.json"}
HOST_REDACT = ["i-wz92cb9tn05dytc2q12c", "i-wz9i4zig6prvi4dz1oqq"]

# headline numbers quoted in the generated README, all read from the sources below
KEY_PDF = ["main2col.pdf", "main.pdf", "main_conf.pdf"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args: str) -> str:
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=60)
        return out.stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def pdf_pages(path: Path) -> str:
    try:
        out = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=60)
        m = re.search(r"Pages:\s+(\d+)", out.stdout or "")
        return m.group(1) if m else "?"
    except Exception:  # noqa: BLE001
        return "?"


def text_chars(pdf: Path, scratch: Path) -> str:
    txt = scratch / (pdf.stem + ".txt")
    try:
        subprocess.run(["pdftotext", "-layout", str(pdf), str(txt)], check=True, timeout=120)
        return f"{txt.stat().st_size:,}"
    except Exception:  # noqa: BLE001
        return "?"


def do_copy() -> list[str]:
    missing: list[str] = []
    if PKG.exists():
        shutil.rmtree(PKG)
    PKG.mkdir(parents=True)
    pairs = (
        [(ROOT / "paper" / n, Path("paper") / n) for n in PAPER_FILES]
        + [(ROOT / "paper" / "latex" / n, Path("paper") / "latex" / n) for n in LATEX_FILES]
        + [(ROOT / "analysis" / n, Path("analysis") / n) for n in ANALYSIS_FILES]
        + [(ROOT / "docs" / "RESULT-MANIFEST.md", Path("docs") / "RESULT-MANIFEST.md")]
    )
    for src, rel in pairs:
        dst = PKG / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not src.exists():
            missing.append(str(src.relative_to(ROOT)))
            continue
        shutil.copy2(src, dst)  # copy2 keeps mtime: check_manifest compares them

    rdir = PKG / "results"
    rdir.mkdir(parents=True, exist_ok=True)
    n_res = 0
    for src in sorted((ROOT / "results").glob("*")):
        if not src.is_file() or src.name in RESULT_EXCLUDE:
            continue
        shutil.copy2(src, rdir / src.name)
        n_res += 1

    fdir = rdir / "figures"
    fdir.mkdir(parents=True, exist_ok=True)
    n_fig = 0
    for src in sorted((ROOT / "results" / "figures").glob("*")):
        if src.suffix.lower() not in {".pdf", ".py", ".drawio"}:
            continue
        shutil.copy2(src, fdir / src.name)
        n_fig += 1

    # Round 37/38: the journal figures live in results/figures/tce/ (the flat
    # figure set above is the ICLT and retired one). Without this the package
    # would carry the manuscript but none of the four figures it cites.
    tdir = fdir / "tce"
    tdir.mkdir(parents=True, exist_ok=True)
    n_tfig = 0
    for src in sorted((ROOT / "results" / "figures" / "tce").glob("*")):
        if not src.is_file() or src.name.startswith("_"):
            continue
        if src.suffix.lower() not in {".pdf", ".py", ".drawio", ".svg"}:
            continue
        shutil.copy2(src, tdir / src.name)
        n_tfig += 1

    hdir = rdir / "host-records"
    hdir.mkdir(parents=True, exist_ok=True)
    n_red = 0
    for src in sorted((ROOT / "results").glob("*host*.txt")):
        text = src.read_text(encoding="utf-8", errors="replace")
        for ident in HOST_REDACT:
            if ident in text:
                text = text.replace(ident, "<redacted: released instance id>")
                n_red += 1
        (hdir / src.name).write_text(text, encoding="utf-8")

    prior = PKG / "prior"
    prior.mkdir(parents=True, exist_ok=True)
    for src_p, dst_name in [
        (ROOT / "results" / "joi_accepted_text.txt", "joi_accepted_text.txt"),
        (ROOT / "results" / "joi_proof_text.txt", "joi_proof_text.glyph-substituted.txt"),
        (ROOT / "source" / "current-paper.pdf", "joi_accepted_proof.pdf"),
    ]:
        if src_p.exists():
            shutil.copy2(src_p, prior / dst_name)

    adir = PKG / "audit"
    adir.mkdir(parents=True, exist_ok=True)
    for src_name, dst_name in [
        ("_overlap2.py", "overlap_ngram.py"),
        ("_p16_repetition.py", "intra_repetition_audit.py"),
    ]:
        src = ROOT / "audit" / src_name
        if src.exists():
            shutil.copy2(src, adir / dst_name)

    print(f"copied : {len(pairs) - len(missing)} fixed + {n_res} results + {n_fig} figure files "
          f"+ {n_tfig} TCE figure files")
    print(f"redacted: {n_red} cloud instance id(s)")
    if missing:
        print("MISSING:")
        for m in missing:
            print("   " + m)
    return missing


def write_docs() -> None:
    scratch = Path(tempfile.mkdtemp(prefix="dsh-doc-"))
    ms = (PKG / "paper" / "MANUSCRIPT.md").read_text(encoding="utf-8")
    conf = (PKG / "paper" / "CONFERENCE.md").read_text(encoding="utf-8")
    rows = []
    for name in KEY_PDF:
        p = PKG / "paper" / "latex" / name
        rows.append((name, pdf_pages(p), f"{p.stat().st_size:,}", text_chars(p, scratch), sha256(p)))
    shutil.rmtree(scratch, ignore_errors=True)
    pg = {name: pages for name, pages, *_ in rows}

    head = git("rev-parse", "HEAD")
    upstream = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    ahead = git("rev-list", "--count", "@{u}..HEAD")
    dirty = git("status", "--porcelain")
    remote = git("rev-parse", "--short", "@{u}")
    push_note = (
        ""
        if ahead == "0"
        else (
            f"**Push status at seal time:** the {ahead} commit(s) above are local only; "
            f"`{upstream}` still points at `{remote}`. No push was attempted while sealing. "
            "Re-run `git push origin main` and the public HEAD will match this package.\n"
        )
    )

    table = "\n".join(
        f"| `{n}` | {pg} | {sz} B | {tc} | `{h}` |" for n, pg, sz, tc, h in rows
    )
    ref28 = re.search(r"^\[28\] .*$", ms, re.M)
    ref28_text = ref28.group(0) if ref28 else ""
    if "unpublished manuscript" in ref28_text:
        status = "prepared (unpublished manuscript)"
    elif "submitted for publication" in ref28_text:
        status = "submitted (submitted for publication)"
    elif "to be published" in ref28_text:
        status = "accepted, not yet published (to be published)"
    elif "in Proc." in ref28_text:
        status = "published (proceedings)"
    else:
        status = "unknown"

    readme = f"""# HANDOFF-37 — TCE journal manuscript and ICLT conference manuscript

**Sealed:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (Asia/Shanghai)
**Repository:** `{ROOT}`
**Git HEAD:** `{head}` · upstream `{upstream}` · **{ahead} commit(s) ahead** · working tree {'clean' if not dirty else 'DIRTY'}
{push_note}**Supersedes:** `{SUPERSEDES}`, the package Codex read as Pack-28 and passed with no P0, P1 or P2. One
change here, and it is a single paragraph of `paper/COVER-LETTER-TCE.md`: the prior-publication overlap is
now stated in the form Codex recommended (Option C), which names what both versions share before naming
what the journal adds. No PDF, table, figure or number changed. `HANDOFF-36` is not rewritten, because it
is the artifact the review certified. Before `HANDOFF-36`, `HANDOFF-35` recorded the pre-push state and
`HANDOFF-34` the Fig. 1 record-strip fix; `HANDOFF-31` carried the 20-page proof and the 18-page
manuscript, and its figure payload was the retired five-figure set. Page counts are 9 / 8 / 6.

> ## Read this first: the commit does not contain the manuscripts
> `.gitignore` line 2 is `/*` with a whitelist, so `paper/`, `chatgpt/`, `codex/` and `audit/` are
> **not tracked by Git**. This package, not a `git clone`, is the complete source of both manuscripts.

## 1. What this package is

| PDF | Pages | Bytes | Text layer | SHA256 |
|---|---:|---:|---:|---|
{table}

**Round 2 (2026-12-01, after Codex Pack-08).** The manuscripts were re-audited table by table
and figure by figure against the result files. Every numeric cell of Tables 3.3, 4.1, 4.2, 4.3
and 4.4 was recomputed and matched. The presentation fixes were: `json.loads` and the
code-style variant names replaced by JSON-greedy / binary-greedy / binary-grid; Figure 2's
x-axis and caption changed from "record size" to payload `r` with the 16-byte envelope charged
in addition; Figure 4's "feasible side" wording changed to a nominal-load statement that
acknowledges earlier p99 deadline misses; Table 4.2 gained its estimator sentence; and a
humanizer pass removed parenthetical em dashes. No number, threshold or verdict changed.

**Round 3 (2026-12-01, user review of code tokens in the body).** Four code spans remained, all of
them reproduction minutiae rather than result-affecting conditions, and all four are gone. Removed:
the kernel build string (`6.1.158-rt58-DR`; the kit is still described as running under PREEMPT_RT,
which is the only part any claim depends on), the build command line (`-O2 -ffp-contract=off`,
recast as "optimisation enabled and floating-point contraction disabled", because contraction is
what the numerical-equivalence argument actually turns on), the commit hash in the data-and-code
statement (the repository URL remains), and the undefined internal term "the manifest" (now "a
released result file"). Neither manuscript contains a backtick code span. No number, threshold or
verdict changed; the three PDFs remain 16 / 14 / 6 pages.

**Round 4 (2026-12-01, after the Codex Pack-09 review).** Codex closed K1 and K2–K7, Round-2 and
Round-3, and returned three P1 claim-scope findings. Each was re-derived from the raw result files
before any edit, and all three were fixed in the text only:

- **H1 host scope.** The `3.70%`, `0.31-0.77%` and `under 1%` receiver loads are AMD64 results, while
  the development kit reports 1.1499% for JSON-greedy and 178.1% for W3, so every interpretive
  statement of those numbers now names the reference AMD64 host (abstract, introduction, results
  discussion, limitations, conclusion; and four corresponding sentences in the ICLT paper).
- **H2 cross-host ranking.** The Limitations sentence asserting that all three hosts agree on the
  ranking at every measured size was false: `results/rdk_s100p_microbench_v2.json` has binary-grid
  cheaper than binary-greedy at n=8 (31.625 vs 37.075 us) and at n=32 (132.6 vs 145.8 us), the reverse
  of AMD64 and of the cloud Arm64 host. The sentence now claims only what holds — JSON-greedy is the
  most expensive on all three hosts at every size, and the order within the binary pair is
  host-dependent at n=8 and n=32.
- **H3 standard-deviation scope.** The 3.0% bound holds for the JSON-greedy baseline (2.96% at n=128,
  2.85% at n=300); across the three implementations the largest median-over-sessions sd/median ratio at
  n>=128 is 6.85% (binary-grid at n=128). Both numbers are now reported.

No table number, threshold or verdict changed. `results/cv_truncation_audit.json` (189,817 B) is
included, so the CV = 0.5 sensitivity interval quoted in Section 6 traces to a released file (Codex P2
item 2). Page counts remain 16 / 14 / 6.

**Round 5 (2026-12-01, after the Codex Pack-10 review).** Codex closed H2, H3-SD, H3-p95 and the rest of
H1, and left one P1 (H1-R) plus one P2 (P2-99). Both were text-only:

- **H1-R.** The TCE sentence "W2 ... and W3 ... are both feasible for all three implementations on the two
  server-class hosts" was false. `results/soc_transfer.json::synthetic` gives W3 on the cloud Arm64 host as
  118.80% (JSON-greedy), 102.96% (binary-greedy) and 20.25% (binary-grid) of one core, so two of the three
  exceed it there; `verdict_flips` in the same file already listed `W3|json_greedy` and `W3|bin_greedy`.
  The sentence now says W2 holds on both server-class hosts, W3 holds for all three only on the reference
  AMD64 host, and reports the cloud Arm64 (20.2 / 103.0 / 118.8%) and kit (32.9 / 155.5 / 178.1%) values.
- **P2-99.** The 3–8% p99 sentence now names its source and estimator: "in the primary AMD64 measurements the
  median over the three sessions of the per-session 99th-percentile-to-median ratio is 3–8% above unity",
  which distinguishes it from the adjacent sd/p95 figures that come from the separate mean re-run.

No table number, threshold or verdict changed. Page counts remain 16 / 14 / 6.

**Round 6 (2026-12-01, after the Codex Pack-11 review).** Codex closed H1-R and P2-99 and raised one P1
(X1), which was a cross-paper version drift rather than a numeric error. TCE Section I described the
ICLT version as not containing "the third measurement host, the compiled counterpart of the cheapest
arm, or either sensitivity analysis", and all three clauses were false against the current source:
`paper/CONFERENCE.md` L22 and L62 state the three-host scope (two server-class hosts plus one
application-core development kit), L62 states the C re-implementation at 14.6x for n = 16, and L143
states the mean-versus-median check at most 1.6% for n >= 8. The absolute clause is replaced by an
increment statement: the conference paper is described as reporting the same criterion, workload and
implementations, naming the same three hosts, and stating the compiled and mean-versus-median checks in
a sentence each; the journal paper as carrying the evidence behind them, namely the host-by-host
comparisons for the cloud Arm64 host and the kit, the per-host split of the W3 verdict, the full
compiled comparison with its bit-exactness check and the bracket it widens, the alternative link-model
convention with the record-length crossover it moves, and the tail-percentile, object-count-variation
and linear-tail sensitivity checks. No table number, threshold or verdict changed; page counts remain
16 / 14 / 6.

**Round 7 (2026-12-01, user audit of every table and figure, then a humanizer pass).** The user asked
whether each table and figure matches the data. All numeric cells were recomputed from the released
result files (290 assertions, 0 failures), including an independent recomputation of the observed-density
rows from `results/nuscenes_joint.npz`; the figure constants (1302 / 651 / 300 / 150 objects per camera,
receiver thresholds 174.2 and 199.8, the 262.4 marker, the 77-object band and q* = 174.2) and the
rendered figure pages were checked as well. No data error was found, but the TCE PDFs carried five
cross-reference defects: four "Section 4.x" references that the build never rewired, and one
"Tables 4.3 and 4.4" that printed as "Table VII and 4.4" because the singular table rule consumed only
the first number. `build_latex.py` gained a Section N.N rule and a two-table plural rule; the five sites
now print Section IV-B, Section III-A, Section IV-A (twice) and Tables VII and VIII. A humanizer pass
then rewrote 28 sentences across the two manuscripts (abstract splits, cleft removal, one elliptical
fragment fixed in each abstract, long sentences split). The numeric-token multiset is identical before
and after (1,464 tokens in the journal manuscript, 587 in the conference manuscript), as are the
citation keys and the dash counts. No table, figure, threshold, verdict or claim changed; page counts
were 16 / 14 / 6 at that point.

**Round 8 (2026-12-01, after the Codex Pack-13 review).** Codex returned CONDITIONALLY ACCEPTED with six
text-level findings and no new data requirement. Each was re-derived from the released result files
before any sentence was touched: `results/microbench_v2.json` gives the codec ratios 2.662, 2.874 and
2.576 at n = 8, 16 and 32, association ratios up to 1.244 over the same range, and 1.558 with a 1.979
association inversion at n = 1; `results/soc_transfer.json` gives 86.1987 - 84.1848 = 2.0139 percentage
points for the nominal-against-simulation comparison and a six-camera JSON threshold of 262.4 objects per
camera on AMD64 against 171.7 on the development kit. The manuscript now says "at high density, record
length changes which budget binds first" and adds that workload, implementation and host can still
reverse or suppress the ordering, instead of "a team that fixes a verbose format early has chosen to be
link-limited"; the ICLT threshold scope now reads "a camera count, an implementation and a host"; the
codec factor is scoped to n = 8-32 with the n = 1 interpreter regime named; the simulation comparison
reads "differ by 2.01 percentage points"; and the two production-fusion-stack statements are marked as
expectations rather than measurements. The abstract now lists the host among the joint properties of
nominal capacity. The TCE cover letter's stale extension list was rewritten: it no longer claims that the
record-length and per-camera-cap sweeps are absent from the conference version, which they are not.
Housekeeping: `results/derived_fields.json` was regenerated from the manuscript after two stale parsers
in `analysis/derive_fields.py` were fixed (218.2 -> 218.3), and Figure 1's field row now prints all eight
fields including the object identity, re-rendered through draw.io and re-passed by `fig0_check.py`
(0 out-of-page, 0 collisions, 0 containment violations). Numeric tokens, citation keys and em dashes:
1,464 -> 1,471 (all ten additions trace to the ratios above), 81 -> 81, 4 -> 4 in the journal manuscript;
587 -> 587, 36 -> 36, 4 -> 4 in the conference manuscript. The 290 numeric assertions still pass. Page
counts are now **16 / 15 / 6**: `main_conf.pdf` returned to six pages after a duplicated sentence was
removed from Section V, and `main2col.pdf` grew by one page because the scope fixes add about fifty
words. No number in any table, threshold, verdict or figure constant changed.

**Round 9 (2026-12-01, after the Codex Pack-14 review).** Codex closed F1–F4, F6, P3-1, P3-2 and both
cross-reference checks, and sustained one open item: the counterfactual production-stack sentence still
read "would move in both directions … would be more expensive", which reads as a settled judgement in
limitations prose. It now reads "A production stack can move cost in either direction: … can reduce cost
… can add it. We do not quantify either direction." The TCE cover letter's "cloud Arm64 column" became
"cloud Arm64 comparisons", because the journal adds per-host comparisons rather than a table column. Two
packaging defects were fixed as well: the previous package was sealed before its commit, so its README
recorded the pre-commit HEAD with a dirty tree, and its REPRODUCE expected a 14-page two-column build
while the build produces 15. This package is sealed after the commit and takes every page count from the
PDFs themselves rather than from a constant. Page counts were 16 / 15 / 6 at that point. No number in any table,
threshold, verdict or figure constant changed; the 290 numeric assertions still pass.

**Round 10 (2026-12-01, user question about claims that are already common knowledge).** The user asked
which of the paper's contributions are standard practice presented as new, and whether removing them
could shorten the paper. The audit found no claim of a known result as new: the classical status of the
inequality is stated explicitly and the closest precedent [23] is cited. It did find the same concession
written twice, in Related Work (244 words) and in Section 3.1 (194 words), citing the same four sources.
The two were consolidated: Related Work keeps the full ancestry including [23] and [31], Section 3.1
keeps one sentence carrying all four citations plus its result pointers, and the duplicated scope
paragraph in Section 5 was compressed to its positive statement. Net change: 161 words removed. No
number, table, figure, threshold, verdict or citation was added or removed: the citation-key count is 81
before and after, and the numeric-token multiset is unchanged. Page counts are now **16 / 14 / 6**; the
two-column build returns to 14 pages with no near-empty last page.

**Round 11 (2026-12-01, push completed and package resealed).** Codex's Pack-15 review returned
CONDITIONALLY ACCEPTED: the three PDFs, both manuscripts, the cover letter and `HANDOFF-14` all READY, and
the only findings were three stale metadata lines inside the DSH review report itself (one page count, one
ahead count, one PDF byte hash). Those were corrected in the report without touching any artifact, because
the artifacts were already consistent. Separately, `git push origin main` had been failing all session with
connect timeouts and connection resets against `github.com:443`; once the network recovered it succeeded and
moved `origin/main` from `ac1d41c` to `8490a11`. This package is sealed with zero commits ahead, so the
push-status line is gone. No source, PDF, figure, number, threshold or page count changed relative to the
previous package; page counts remain **16 / 14 / 6** and the 290 numeric assertions still pass.

**Round 12 (2026-12-01, AI-use declaration replaced).** The authors replaced the AI-use declaration in both
manuscripts with a verbatim statement naming ChatGPT 6.1 Sol (OpenAI) for code implementation assistance,
literature search and language editing, and taking full responsibility for the output. At the new wording
the conference paper grew by two lines and reached seven pages against its six-page submission cap, so the
two failure-mode caveats at the end of Section 4.1 were consolidated into one sentence that points to
Section 6, where both are stated with their consequences; the build returned to six pages. No number,
table, figure, threshold or reference changed, and citation brackets remain 81 in the journal manuscript
and 36 in the conference manuscript.

**Round 13 (2026-12-01, the disclosure propagated to every document that carries it).** The authors asked
for the AI-use statement to be carried everywhere it appears, not only in the two manuscripts. The same
sentence now also stands in the cover letter's disclosure paragraph, in the upload checklist's verification
item, in the internal submission checklist and in the decision log. The self-overlap audit was regenerated
from the new text: its illustrative n-grams changed and the journal-to-prior overlap at n = 8 moved from 51
to 52 shared grams (0.446% to 0.414% of the journal manuscript), at n = 12 from 14 to 15 (0.122% to 0.119%).
No manuscript number, table, figure, threshold or page count changed, and the three PDFs are byte-identical
to the previous package.

**Round 14 (2026-12-01, the workload caveat moved back to the point of use).** Round 12 had condensed the two
workload caveats at the end of Section 4.1 of the conference paper into a pointer to Section 6, which is what
made room for the longer AI-use declaration. The authors asked for the caveats to stand where the numbers
they bound are reported. The geometric-proxy caveat is now stated in full at that point, the 2 Hz assumption
is stated in one clause that keeps the pointer to Section 6 for its consequences, and the duplicated
restatement of the heuristic caveat in Section 4.2 was removed because Section 6 already carries it. The
conference paper is still six pages; the journal manuscript is untouched and its two PDFs have identical
text layers to the previous package.

**Round 15 (2026-12-01, the AI-use declaration rephrased).** The authors asked for the same declaration in
different words, keeping the same model. The sentence now reads: "The authors were assisted in preparing this
manuscript by ChatGPT 6.1 Sol (OpenAI), which was used for code implementation, literature search and language
editing. All output was reviewed and edited by the authors, who accept full responsibility for its content."
It shares no eight-word sequence with the earlier accepted paper, where the previous wording shared twenty of
thirty-four; the journal-to-prior overlap therefore falls from 52 to 33 shared eight-grams at n = 8 (0.414% to
0.263% of the journal manuscript) and from 15 to 8 at n = 12. The three uses, the model and the responsibility
statement are unchanged. Page counts remain 16 / 14 / 6.

**Round 16 (2026-12-01, the self-referential pointers removed).** The authors read several sentences as pointer
text that tells the reader only that information lives somewhere else, and asked for them to go. Six places were
changed: the Section 4 roadmap sentence that listed what each subsection reports; the sentence at the end of
Section 3.8 announcing that Section 6 states the bound; the clause in the conclusion announcing that the paper
states the conditions under which its numbers were obtained; the caveat sentence in Section 3.5, which described
where the caveats are stated instead of stating them; and the two clauses that ended a journal sentence with
"Section 6 states what that assumption costs" and a conference sentence with "Section 6 states what that brackets
out". Each section now opens on content, and the caveats stand where the numbers they bound are reported. No
number, table, figure, threshold or reference changed; page counts remain 16 / 14 / 6.

**Round 17 (2026-12-01, humanizer pass on both manuscripts).** Editing followed the academic-humanizer catalog:
no new claim, no softened number, no citation touched. What changed: both conclusions stop framing the paper as
something that made a question answerable and say instead that it answers one question that has to be settled
before target hardware is selected; the sixty-word sentence that described the link and the receiver in one
breath is now two sentences; the sixty-six-word four-clause scope sentence in the conference paper is now four
sentences; "The resulting per-camera object count" became "Per-camera object counts", which also removes one of
the thirteen paragraphs that opened on "The"; the single negative parallelism in the conference paper is gone;
and one of the three occurrences of "measured rather than assumed" now reads "is itself measurable, not assumed".
The four em dashes in each manuscript are inside ISO reference titles and were left verbatim, because the
humanizer's rule against em dashes cannot override the rule that citations are never altered.

**Round 18 (2026-12-02, after the Codex Pack-16 review).** Codex returned CONDITIONALLY ACCEPTED with one P1 and
three P2 findings, all text-only. The P1 was a sentence in the conference paper's introduction — "the gateway is
the part of the architecture a programme can make cheap … only a link and a core". The paper measures no BOM,
sourcing or procurement cost and the journal manuscript already disclaims exactly that claim, so the sentence was
replaced with an architecture-only statement plus an explicit scope line. The three P2 findings: the conference
paper called the three-implementation spread "therefore attributable to two named factors", which reads as a
factorial decomposition it is not — it now says the pairwise contrasts are constructed around two named changes
and are not a factorial decomposition, with the following sentence carrying the cost-versus-accuracy boundary;
the journal manuscript said "the 2 Hz annotation rate is assumed, not measured, to stand for the frame rate",
which misattributes the assumption to the annotation rate — it now says that treating the 2 Hz keyframe
annotation as a 30 Hz per-frame count is an assumption about update rate; and the overlap provenance was stale —
`results/selfoverlap_current.json` was regenerated after the final text edits, `RESULT-MANIFEST.md` now points at
it instead of claiming a zero 8-gram overlap, and the submission checklist's 0.0% rows and its draft letter
sentence were corrected to the measured 0.26% with no shared 20-gram. The build statistics also stopped counting
the `T1/ptm/m/scit` font-substitution warning as a broken reference, which is why `undefined` now reads 0 for
`main` and `main2col` instead of 1. Page counts are 16 / 14 / 6.

**Rounds 19 to 21 (2026-12-02) are sealed into `HANDOFF-22` but not listed here.** Round 19 added the
commercial/cost phrase gate (`analysis/phrase_gate.py`, with `--selftest`) and a desk-reject health check in
`paper/SUBMIT-CHECKLIST.md`; Round 20 registered both gate commands in `REPRODUCE.md` and sent
`citation_gate.py` to DataCite when `export.arxiv.org` refuses the host; Round 21 was Codex's Pack-20 review,
which returned ACCEPTED / READY with no text change. None of the three touched manuscript text — which is why
this list skips from 18 to 22, and why the two ledgers must be read together rather than separately.

**Round 22 (2026-12-03, the JoI identifier restored).** The authors supplied the publisher's article page:
*J. Imaging* **2026**, 12(12), 607, `https://doi.org/10.3390/jimaging12120607`, 28 November 2026. That
identifier had been extrapolated in November and refused to resolve, which is why [18] had been recast as
"in press" plus a Preprints.org DOI. It resolves now: the handle record answers `responseCode 1` and points at
`https://www.mdpi.com/2313-433X/12/12/607`, and Crossref holds the work with the same title, both authors,
*Journal of Imaging*, volume 12, issue 12, page 607, issued 2026-11-28, `content-version: vor`, CC BY 4.0,
22 pages. [18] in both manuscripts now cites the published article; the cover letter says "now published" and
cites the same locator, keeping one clause that names the Preprints.org posting as an earlier version of that
paper — a disclosure, not a citation. Because "the DOI is not registered" had been written into
`analysis/citation_gate.py`, `analysis/crossref_verify.py`, `analysis/fix_p004_m06.py` and
`results/JOI-TEXT-PROVENANCE.md`, all four were corrected in the same commit.
`results/crossref_check.json` now holds all 25 cited DOIs, up from 12 stored records before this run. Page
counts are 16 / 14 / 6.

**Round 23 (2026-12-03, the corresponding author's three objections).** The author raised three: the
core validation used a geometric proxy rather than detector output and lacked automotive-grade
measurement; the theoretical content read as an inequality plus measured curves rather than as a
transferable result; and the two regimes were reported without a located boundary between them. Each
is answered in the manuscripts rather than in prose.

(i) *Proxy.* One inference pass with the VisDrone-trained YOLO26n checkpoint of [18] over the 548
labelled VisDrone validation images, at a 0.01 confidence floor with the thresholds applied offline
to the same run, gives 49.97 objects per image against 70.73 annotations on the same images — 29.4%
fewer, median per-image ratio 0.732, Wilcoxon signed-rank p = 2.8e-71. The proxy's bias is therefore
signed, and in the direction that makes every reported load conservative; the detector density is
also inverted per camera, 91.8 / 202.3 / 222.1 cameras at 30 Hz on the reference host. No automotive
SoC was measured and none is claimed.

(ii) *Theory.* §3.8 states the criterion as a decision problem: a partition of the density axis into
three regions (monotonicity, not a new inequality); the scaling exponent −1/γ with γ measured on the
segment containing the crossing; the host-margin factor R = 1/ρ, a pointwise admissible-transfer
bound that assumes no proportionality; and the resolution law with its two independent error terms,
δn = sqrt((zσ_ρ/|∂ρ/∂n|)² + δ_bench²), the trace term falling as τ^(−1/2). §4.5 evaluates all four.

(iii) *Boundary.* The edge is located at 262.4 ± 1.11 objects per camera at six cameras and 174.2 ±
0.44 at twelve on the reference host, 171.7 and 129.6 on the development kit; it scales as N^(−0.61)
against the −1 a per-object cost implies; a scalar host transfer is **falsified** for two of the
three implementations (ratio variation 16–29%, out-of-sample error up to 60 objects); the host margin
at the observed density is 18–318×, which is the quantitative answer to the automotive-SoC gap. Three
sentences that said no boundary could be located were replaced; the replacement is the only place in
the package where an earlier claim is withdrawn. Page counts are 19 / 17 / 6 (from 16 / 14 / 6); the
TCE two-column build is therefore 9 pages over the 8 included, at the journal's US$250 per page.

**Round 24 (2026-12-03, the theory objection treated as an instruction).** The corresponding author
quoted the reviewer the manuscript is likely to meet: beyond interface specialisation, what does the
method add to queueing or resource-allocation theory, and if the answer is weak the paper reads as an
engineering report rather than as theory. The previous answer was judged insufficient, so Section III-H
was rebuilt rather than re-worded.

(i) *The inverse, named.* One frontier read two ways: the density frontier (the inverse of S at
C/(N f)) and the capacity frontier C/(f S(n)), with reciprocal elasticities d ln n*/d ln N = -1/gamma
and d ln N*/d ln n = -gamma, and the four multiplicative levers (budget, host speed, record length,
density). The roofline reading [21] is the gamma = 1 case in which both roofs are constants and the
crossover moves linearly.

(ii) *Four independent checks, all within 5%.* Six to twelve cameras: measured ratio 0.6638, law
0.6957, linear model 0.50. Host shift at six cameras: predicted 0.845 and 0.682 from the host's own
cost ratio at the crossing, measured 0.815 and 0.655. Detector density over a 3.14x range: the
capacity ratio 6.14x implies gamma 1.588 against 1.552 measured on the curve, with the other two
implementations agreeing to 5.1% and 0.9%.

(iii) *Stability is not a deadline.* Under equal sharing of the period the miss probability is the
upper tail of the measured count distribution at the inverted threshold, so the utilisation condition
is a point on a curve: N f E[S] = 1 at 740 cameras with a measured miss probability of 0.361, against
51 cameras at which no measured frame misses (factor 14.5), and the quantile law N of eps =
C/(f S(q at 1-eps)) giving 1,100 / 572 / 362 / 266 / 171 / 96 cameras at eps = 0.5 / 0.25 / 0.1 /
0.05 / 0.01 / 1e-3. FIFO serves the late cameras worse than equal sharing, so every figure is an
upper bound; no inequality, stability or delay result is claimed.

(iv) *Measured workload on the rig.* `analysis/nuscenes_mini_detector.py` runs a COCO-pretrained
YOLO26n over the camera images of the nuScenes v1.0-mini keyframes and pairs every count with the
projection of the same frame; `results/nuscenes_mini_detector.json` records the paired and joint
distributions and the six-camera load. The class sets differ, so the paired ratio is a density
comparison and not the bias measurement; the VisDrone pair of Round 23 remains the bias measurement.

(v) *New files.* `analysis/capacity_leverage.py` writes `results/capacity_leverage.json` and `.md`;
`analysis/nuscenes_mini_detector.py` writes `results/nuscenes_mini_detector.json` and `.md`.
Contribution item (6) of Section I, a new Section IV-D paragraph and two sentences in Section IV-E
carry the result into the manuscript; the cover letter records it as extension item 4. Page counts
are 20 / 18 / 6, so the TCE two-column build is 10 pages over the 8 included, at US$250 per page
(US$2,500).

- `paper/MANUSCRIPT.md` is the **build input** for both TCE PDFs (`main.tex` single column,
  `main2col.tex` two column). `paper/CONFERENCE.md` builds `main_conf.pdf` (ICLT, 6-page initial
  submission cap).
- `paper/COVER-LETTER-TCE.md` is the submission letter; its status wording must match Section I of
  the manuscript — `analysis/iclt_status.py --check` reports the current pair.
- `paper/00-abstract.md` … `paper/07-conclusion.md` are per-section snapshots regenerated by
  `analysis/split_sections.py`; if they ever disagree with `MANUSCRIPT.md`, the manuscript wins.

## 2. Prior-publication status recorded in this package

Reference [28] currently reads (verbatim): `{ref28.group(0) if ref28 else 'NOT FOUND'}`
Detected status token: **{status}**. The conference paper had **not** been submitted when this
package was sealed; the reference is the IEEE-style `unpublished manuscript` form, and Section I
says it "has been prepared for" ICLT 2026. The public ICLT regular deadline (2026-10-30) and
notification date (2026-11-15) have passed; 2026-12-10 is the author's internal date, not a public
deadline, and the author confirmed on 2026-12-01 that the channel is available. Before uploading
to the Transactions, run `python analysis/iclt_status.py prepared|submitted|accepted` to record the
true state; `published` requires `--pages` and, only if the publisher has assigned one,
`--doi`; it must not be used on an acceptance e-mail. `--check` must report the same state for the manuscript and the letter.

## 3. What the paper claims

One sentence: *a measurement-based, receiver-side capacity assessment for object-list gateways, in
which the measured object-count-dependent median receiver service-demand curve is mapped to camera
count and objects per frame under a stated two-budget criterion, and the resulting nominal
feasibility classification is shown to vary across the evaluated implementations and hosts.*

The evidence is a measured per-message service-time curve of a decode-and-associate receiver on
three implementations and three hosts (x86, cloud Arm64, six-core application-class Arm kit under
PREEMPT_RT), inverted into camera count and objects per frame over a workload derived from 204,894
annotated nuScenes camera views; the amortised ratio S(n)/n is derived from that curve and is not
an independent per-object measurement. At dataset densities the three implementations agree; in a
synthetic twelve-camera, 300-object envelope the **verdict** differs between implementations. The
criterion is an instance of classical utilisation and service-curve arguments; the contribution is
the measured input and the inversion. No measurement is taken on an automotive SoC, a production
ECU or a vehicle; the criterion is a nominal rate test, not a queueing-stability result and not a
deadline guarantee, and the package states that in Section I, Section V, Section VI and the
abstract.

The §3.6 synthetic object count is **unbounded above**: the 300-object boundary is the last
measured service-curve knot, and `service_us(n)` applies a **right-endpoint hold at S(300)** for
n > 300. No object-count cap is applied in the simulated workloads; the separate
`truncation_sweep()` is the only experiment that passes `obj_cap`. The No.19 audit re-ran the
10-seed CV cells: the W3 integer-sampler mean is 200.000 at every CV, and a hypothetical
min(n, 300) would have reduced it to 187.674 at CV = 0.5. The W3 load decrease with CV is
therefore a right-endpoint-hold effect, not an object-count truncation. The No.20 lock also
distinguishes the event simulation's *mean assigned service time from the median curve* from
the empirical mean service demand E[S], which was not retained; the illustrative linear-tail
scenario is not an empirical lower bound. The manuscript's §3.7 sentence was corrected to say
so; no number, threshold or verdict changed.

**Round 25 (2026-12-03, the constraint set read as a normal vector).** Section III-H writes the
receiver criterion in logs and reads its boundary as a hyperplane in (camera count, density, frame
rate, host speed, budget) with normal (1, gamma, 1, -1, -1), so camera count, frame rate, host speed
and budget trade at parity while density trades at the measured exponent. The same round reports the
far edge of the decisive band as not located rather than extrapolated, and states why the extension
campaign was not merged into the primary table.

**Round 26 (2026-12-03, Codex Pack-21 on novelty).** Codex returned **N2 (weak)**: the three
components are each N1, the object is a weak combination rather than a new mechanism, N3 is not
supported and N0 does not hold. The ruling forbids upgrading the title, abstract or contributions to
new theory / theorem / mechanism. No wording was upgraded; the verdict and the P3 list are recorded
in `NOVELTY_CHECK.md` Section 7. The manuscripts were left untouched at that point, because Pack-22
had been built against their hashes.

**Round 27 (2026-12-03, Codex Pack-22: the sign of the proxy's bias).** Codex rejected Pack-22 on a
P1 self-contradiction: Section IV-A said the direction of the proxy's error was known and the load
conservative, the same section said the sign was not established, and Section VI said every load was
conservative, while our own `results/nuscenes_class_gap.json` has the class-corrected density 9.587
**above** the projection 8.296 at tau = 0.10. One logical change was applied at nine sites in the
TCE manuscript and two in the conference manuscript: the direction is claimed only on the
same-class comparison (548 VisDrone images, 29.4% fewer detector objects), and on this dataset's
class sets the density is bracketed at 3.8-9.6 with the six-camera load below 5.8% of a core
throughout. This is a recorded reduction in claim strength; the original sentence is transcribed in
`AGENTS-LESSONS.md` L98. The page cost was paid by deleting seven duplicated passages (-828
characters), returning the builds to 21 / 18 / 6 pages.

**Round 28 (2026-12-03, the venue rules read verbatim).** The TCE submission page and the IEEE
Author Center page it links were read live (HTTP 200) and transcribed to
`paper/TCE-VENUE-RULES.md`: a *recommended* maximum of 12 pages for technical papers, US$250 per
page above 8, overlength charges mandatory and separate from Open Access fees, an APC of US$2,800
for articles submitted in 2026, a clause refusing commercial product names, and a 30% similarity
ceiling. TCE's own page states **no abstract word limit**; the IEEE guidance it points at says one
paragraph, up to 250 words. The trademark clause is not triggered: the only commercial product
names are inside the title of reference [17].

**Round 29 (2026-12-03, the defensive register removed).** An audit of all three submitted files
classified 34 passages against four tests (deletion, repetition, voice, presupposition) and removed
them: net -3,265 characters. Both manuscripts had a subsection titled "Scope of these methods (what
is *not* claimed)"; the TCE one was deleted and the ICLT one rewritten as "Compiled reference",
keeping the 14.6x C-implementation result and the line that the criterion transfers while the
numbers do not. The cover letter was still carrying a survivor of the Round-27 retracted claim
("so the reported loads are conservative"), which contradicted Section IV-A; it was removed. The 21
groups deliberately kept as claim-scope boundaries are listed with their reasons in
`paper/DEFENSIVE-WRITING-AUDIT.md`. No claim was weakened in this round.

**Round 30 (2026-12-03, the abstract to 250 words and the two dangling symbols).** The abstract is
compressed from 402 to 250 words, keeping the 262/174 object counts, the 18-318x host margin, the
3.8-9.6 density bracket, 29.4% and 3.70%, and dropping the defensive closing sentence about
automotive SoCs. Section III-H now defines the two symbols Codex flagged: `s_h = S_ref(n)/S_h(n)` is
a host's speed relative to the reference host, and `epsilon` is a per-camera-frame miss probability.
Net -122 words; the builds stay at 20 / 18 / 6 pages. Because a shorter abstract re-queues the
floats, Fig. 1 and Fig. 5 moved one page *later* in the two-column build, and their manifest page
numbers were corrected from the compiled `.aux` rather than assumed.

**Round 31 (2026-12-03, the figure audit and the host-margin route).** All five TCE figures and both
ICLT figures were checked caption-to-code-to-JSON. The four link caps (1,302 / 651 / 300 / 150), the
two receiver thresholds (174.2 / 199.8), the two crossovers (163.4 / 140.4), the 262.4 threshold, the
174.2 cap, the 33.3 ms frame period and the workload markers (6.2 / 30 / 77, 50 / 157, W2-W4) all
reproduce from `results/*.json`. Four caption defects were repaired: Fig. 3 called a dashed line
dotted, Fig. 4 called a dotted line dashed, Fig. 5(a)'s curves are log-log fits through the inverted
points and now say so (including that they are extrapolated above the 300-object ceiling), and Fig. 4's
claim that "deadline misses begin earlier" was unsupported by the seven-point sweep — the only
sub-boundary point, q = 150, has p99 = 2.66 ms and zero misses — so the sentence was removed rather
than re-worded. Separately, `regime_boundary.py::invariance_radius()` still charged `S(1)` to a camera
that saw no object, so Section IV-E disagreed with Table 4.4 (0.77%) and with
`derived_fields.margin_at_mean` (129.6 / 318.4). Recomputed on the measured `S(0)` the same script now
returns 129.6 / 318.4 / 309.5, and the manuscript, the cover letter and the manifest note were
synchronised. Two artifacts record the work: `paper/FIGURE-CLAIM-AUDIT.md` (the per-figure ledger, the
six edits, and the four items checked and deliberately left alone) and the `_figaudit/` scratch
scripts (`locate.py`, `check_R.py`, `w4check2.py`, `trunc.py`), which are not part of the package.

**Round 32 (2026-12-03, references verified and the em dashes removed).** Every reference was checked
against a primary source rather than against our own memory. The 25 DOI entries match Crossref by
title and year (`results/crossref_check.json`, 0 failures; the only two flagged rows were parsing
artifacts, an ISCAS-2000 record with no year field and a `vol. 2050` read as a year). The three arXiv
identifiers match the arXiv API by title: 1912.11234 is *Computation Reallocation for Object Detection*
and its record carries `ICLR2020`, 2012.04265 is *Learning to Generate Content-Aware Dynamic
Detectors*, 2609.35910 is *The Decision Value of Perception Compute*. Both ISO entries are real: the
ISO 23150-2:2026 title is verbatim in the catalogue record and part 1 exists as the standard part 2
builds on. All 31 are cited at least once, the numbering is contiguous, and no citation is undefined.
Four page ranges used a hyphen where IEEE style wants an en dash; both ISO entries lacked their
issuing body; [3] lacked its ICLR venue. All three are corrected. Then all 36 em dashes in the prose
were recast as commas, colons, parentheses or a sentence break; the four em dashes that remain are
inside the two ISO titles, which are quoted verbatim. The abstract falls from 250 to 248 words because
two em dashes had been counted as tokens. Page counts stay at 20 / 18 / 6 and no figure moved.

**Round 35 (2026-12-03, the topology of [16] and a package sealed after its own commit).** Codex's second
focused audit accepted the level correction and sustained two P2s. The first was architecture: the sentence
still said the closest systems exchange information "between cameras and a fusion point", but [16] is
cooperative perception among connected vehicles, which our own Table 2.1 records as `inter-vehicle`. It now
reads "exchange object-level information across cameras ... [14], or feature-level information across
connected vehicles ... [16]", and the benchmark [17] is no longer called an exchange system ("Two further
works sit outside that layer"). The second P2 was provenance: HANDOFF-30 was built at 18:18:48 and the
source commit landed at 18:20:29, so its README named HEAD 3cf01d8 while the package was reported as
c42147d. The builder now runs after the commit, so the README carries the commit it names, the true ahead
count and a clean tree. The previous pack's title also said "two P3" where its body listed three; that is
corrected.

**Round 33 (2026-12-03, the four `UNVERIFIED` claim spots closed from the source PDFs).** The three papers
the claim ledger had listed as needing the original text were supplied, and the ISO part 1 record was read
on iso.org. [14] and [30] are confirmed verbatim and unchanged: Argus orders "the camera and object
inspection sequence" and distributes "the workload across smart cameras" (p. 1), and the roadside lidar
node measures "the time difference between the lidar driver's timestamp and the arrival of the final object
list message", where "99.88% of the messages in our dataset meet this 100 ms deadline" at 10 Hz on a Jetson
Orin NX (p. 13). [31] was mis-stated in the manuscript, not in the reference. Its delay and backlog bounds
run on "81 instances of TL with each, 61116 data points divided into 9 meaningful subserver configurations"
(p. 7); the "1, 4, 8, 10, 16 streams" sweep is its RQ2, the CPU cost of the logging method (p. 8). The
sentence no longer attributes that sweep to the bounds. The ISO 23150-1:2026 page reads "Part 1: General
information and principles", so [1] needed no change. The extracted texts and the probe scripts are in
`_refcheck/` and are not part of the package.

**Round 34 (2026-12-03, one citation was placed in the wrong class and the source text fixed it).**
Codex's `CODEX-REVIEW-EVIDENCE-PACK-24` returned PASS on three axes and one P2 on the fourth: [16] was
grouped under "object-level messages". The CVF open-access PDF of Jin et al. says: "There are three
primary methods for sharing information in V2X communication: (1) sharing raw sensor data (early
fusion), (2) sharing intermediate features of deep learning-based detection networks (intermediate
fusion), and (3) sharing detection results (late fusion) ... Therefore, we focus on intermediate fusion
in this work." The string `object-list` does not occur anywhere in that paper. Both manuscripts now name
the level per citation, and Table 2.1 (`feature / object`) no longer contradicts the prose. Two
report-level P3s from the same review are fixed here as well: the arXiv record for 1912.11234 carries
`ICLR2020` in `arxiv:comment`, not `journal_ref`; and the claim-attribution matrix has 31 rows of which
4 were pre-checked, not 27. Page counts stay at 20 / 18 / 6 and no figure moved.

**Round 36 (2026-12-03, the audit loop closed).** Codex returned **ACCEPTED / CLOSED** on Pack-26: both
C25 items closed, three P3s closed, no P0, P1 or P2, and no editing request. Its three instructions were
followed: `HANDOFF-31` stays the baseline, `HANDOFF-30` is not rewritten (`3cf01d8 / DIRTY` is the true
record of that seal and editing it would falsify provenance), and the audit loop stopped so the work could
move to submission. The freeze held to the byte: `MANUSCRIPT.md` 106,437 B, `CONFERENCE.md` 36,075 B,
PDFs 20 / 18 / 6.

**Round 37 (2026-12-05, the journal manuscript cut to the eight-page ceiling).** The corresponding author
read the manuscript as a conference paper and asked for a TCE-shaped one; the venue charges USD 250 for
page nine. Body text (headings and references excluded) went from 15,890 to 5,984 words, and the abstract
from 249 to 234, ordered background,
problem, method, numbers, conclusion, with no citation, equation or abbreviation. Section III collapsed
from eight subsections to six and Section IV now carries host portability (4.5) and the budget crossover
(4.6) on their own. All four journal figures were redrawn at true print size in `results/figures/tce/`:
Fig. 1 a two-panel system model and four-step route with an editable `.drawio` source, Fig. 2 the
measurement platform, Fig. 3 the measured curves and their inversion, Fig. 4 the regime map and the host
margin. `IEEEtran.cls` V1.8b and the `lettersize,journal` options come from the official IEEE Transactions
template. The ICLT manuscript and `main_conf.pdf` were not touched. Page counts became 9 / 8 / 6.

**Round 38 (2026-12-05, Fig. 2 rebuilt again and the submission files swept for host-local references).**
The first platform figure was judged thin: four text columns, a dead right margin and no visual statement of
what was being measured. It was rebuilt at 7.16 x 2.15 in with a 7.0 pt floor as a 2x2 codec-by-association
design grid (the fourth cell drawn as `not implemented`, which is why there are three receivers and not
four), a dashed timing bracket carrying `S(n)`, three host cards marked primary or replication, a protocol
timeline with the cooling interval between sessions rather than inside one, and three workload blocks.
Growing the figure to 2.15 in pushed the build to nine pages, so the page was recovered from float spacing
(`dbltopnumber` 2, `textfloatsep` 8 pt) rather than from type size. In the same pass every submission-facing
document was scanned for references only a local checkout can resolve: the manuscript and the PDF contained
none, and the cover letter's one `analysis/` path became "the status helper". The ICLT disclosure in
Section I and reference [28] stay, because the authors' route is conference first and journal by internal
recommendation.

**Round 39 (2026-12-05, the build checked line by line against the official IEEE template).** The archive
`IEEE-Transactions-LaTeX2e-templates-and-instructions.zip` was opened and `bare_jrnl_new_sample4.tex`
compared with the generated `main2col.tex`. Identical: the `lettersize,journal` class options, the
`IEEEtran` class file V1.8b byte for byte (SHA256 `B0EB3567…`, 288,451 B), the abstract and index-term
environments, an `IEEEPARstart` drop cap on the first paragraph of Section I, two columns at 10 pt on
letter paper, and every class default for margins, column width and heading style. Two differences were
fixed because they print: the byline stacked the affiliation and the corresponding e-mail under the
author names instead of using the template's thanks footnote, and no running head was set, so the pages
carried none. Three remain, deliberately: the reference list is a hanging-indent block rather than the
`thebibliography` environment (visually identical, but converting 31 hand-numbered entries to cite
keys would re-break every page for no reader-visible gain); there are no `IEEEbiography` blocks, which
IEEE Transactions want at acceptance rather than at submission; and the build adds `fontenc[T1]`,
`inputenc`, `booktabs`, `tabularx`, `caption`, `placeins`, `hyperref` and `xurl` on top of the
template's package list. The running head names the journal but not a volume, number or date, because
the paper has none yet. Page count stayed 8 and overfull boxes stayed 0 through the change.

**Round 40 (2026-12-05, Fig. 1's record strip brought to the depth of the camera stack).** The author
counted the layers: the camera stack in panel (a) is drawn four deep (solid, thin, grey, dashed), the
record strip beside it only three, so the two piles read as different record counts. The strip now uses
the same four-step ramp and the same dashed backmost, and the ellipsis and the `n records` label moved six
points right to clear the extra layer. Fig. 1 was re-audited afterwards: 0 out-of-page, 0 out-of-owner-box,
0 ink collisions, 0 stroke-over-text, body text minimum 7.02 pt. Page count stays 8 and the four captions
stay on pages 3, 4, 5 and 7.

**Round 41 (2026-12-05, the cover letter checked against the manuscript it describes).** Codex Pack-27
returned one P1 on `paper/COVER-LETTER-TCE.md` and closed everything else: the eight-page scientific
content ACCEPTED locally, the PDF and figure build PASS, the ICLT artifact PASS and unchanged, HANDOFF-34
integrity PASS, no new experiment required. The P1 sentence said the manuscript "contains five figures and
nine tables" and pointed at "Table 3.1"; `main2col.pdf` has four figures and three tables (2.1, 4.1, 4.2)
and the link rates are Section III-B. It is replaced by the four-figure/three-table sentence with that
section pointer. Checking the rest of the letter against the built PDF found four further drifts, all
corrected in the same pass: "within 5%" is 4% in the paper; the clause "the per-object-cost model is 25%
low" has no counterpart anywhere in the paper and is deleted; "36%" is 36.1%, and the 14.5x capacity gap
now shows the two numbers it divides (740 against 51 cameras); and "pointwise dominance" is the paper's
"pointwise transfer bound".

The prior-publication list was then checked line by line against the frozen `main_conf.pdf`, which is what
an editor would read. That paper already reports the two server-class hosts and the development kit in its
scope, the boundary on the kit at 172 and 130 objects per camera, the compiled arm as bit-exact and 14.6x
faster at n = 16, and the mean-versus-median check at 1.6%. Three of the four extensions the letter claimed
were therefore already conference material: the hosts, the compiled cross-check and the sensitivity check
are no longer presented as new. The letter now claims what the journal actually adds — the conditioning of
the inversion (elasticities, reliability reading, falsification of scalar host transfer), the host-margin
bracket, the W3 loads on the non-reference hosts, and the absolute compiled times. This is a reduction in
claim scope, recorded here because it changes what we assert to an editor, not what the manuscript says.

No PDF was rebuilt for this round. `main2col.pdf` 488,910 B / 8 pages, `main.pdf` 476,279 B / 9 pages,
`main_conf.pdf` 343,264 B / 6 pages, all byte-identical to HANDOFF-34. Both DOIs the letter cites were
re-resolved on 2026-12-05: 10.3390/jimaging12120607 in Crossref (*J. Imaging* 12(12):607) and
10.20944/preprints202611.1810.v1 in Crossref — DataCite answers 404 for Preprints.org DOIs, so the
registration agency matters. The GitHub repository was made public on 2026-12-05 (`private: false`, MIT,
`pushed_at` 2026-12-03T11:35Z), which makes the "released at" statement in the manuscript true of the
repository; the branch it served until Round 42 was `8522ac6`, so the local commits then above carried
the TCE figure sources that the public copy did not yet have.

**Round 42 (2026-12-05, the seven local commits published).** The author authorised the push. `git push
origin main` moved `origin/main` from `8522ac6` to the commit that carries the four journal figure
sources (`results/figures/tce/*.py`, `*.drawio`), the eight-page build in `analysis/build_latex.py` and
the handoff tooling, so the statement that the code and derived data are released at the repository URL
now holds for the figures as well as for the tables. `HANDOFF-35` recorded the pre-push state on purpose
and is not rewritten. Nothing inside this package changed except the git line in this README.

The cover letter's prior-publication list stands as narrowed in Round 41. The author's standing
instruction is to keep the most favourable framing that survives scrutiny; the three items removed
(the three hosts, the compiled cross-check, the mean-versus-median check) are falsifiable by reading the
conference paper we ourselves disclose as reference [28], so they stay out until Codex answers Pack-28
Q2, which puts the restore-or-keep question in front of it together with the author's instruction.

**Round 43 (2026-12-05, Pack-28 closed the loop and chose the overlap wording).** Codex returned
ACCEPTED / CLOSED for the local manuscript and package scope: no P0, no P1, no P2 manuscript finding,
HANDOFF-36 manifest-consistent, the public repository current, and the Pack-27 P1 closed. It recommended
one edit to the letter — the Option C overlap sentence, quoted verbatim in the review:

> Both versions report the same three hosts, the compiled cross-check, and the mean-versus-median load
> check. The journal adds the conditioning of the inversion, the host-margin bracket, and the absolute
> compiled timings; these additions are summarized below.

That sentence is now in the letter verbatim, followed by the same three-part explanation. The three
candidates had been: A, restore the three items as journal-only claims (falsified by reference [28]); B,
say nothing about the overlap (safe but loses the breadth); C, name the overlap and the additions in one
paragraph (adopted). Codex also ruled on the author's instruction to report only favourable material: it
cannot be applied literally. Permitted are leading with the strongest true result, dropping redundant
secondary sensitivity from the letter, and framing a robustness result as a contribution; not permitted
are claiming as new a result that [28] already reports, saying no adverse result exists, omitting a
primary outcome that changes the interpretation, or answering a reviewer's explicit concern with the
favourable subset only. The letter already reports the reliability reading (36.1% of measured frames at
740 cameras, 51 cameras at zero misses) and keeps it, which is the distinction between framing and
suppression.

Two items remain for upload time and are the only placeholders left in the letter: `[DATE]`, and the
`[prepared for / submitted to]` bracket whose value also decides the reference [28] suffix in the
manuscript. Filling the second one changes `MANUSCRIPT.md`, so it requires a rebuild of the TCE PDFs and
one more reseal; that is the single remaining editorially meaningful operation. No PDF was rebuilt in
this round: 488,910 / 476,279 / 343,264 B, 8 / 9 / 6 pages, byte-identical to HANDOFF-36.

## 4. What is not in this package

- The **18-page manuscript** that `HANDOFF-31` sealed. It exists only inside that archive. This package
  carries the 8-page journal manuscript that replaced it, and nothing in this package should be read
  against the 18-page numbers.
- The ICLT **4-page final version** required if the conference paper is selected for the TCE route
  does not exist yet; only the 6-page initial-submission build does.
- No TCE submission has been made. The route requires ICLT acceptance, committee selection and an
  invitation before the Transaction Paper is submitted; do not submit the TCE version while the
  ICLT version is under review.
- No similarity report from the publisher (Crossref Similarity Check runs at submission). The
  internal n-gram audit in `results/similarity_audit.json` is **not** a similarity score.
- No reviewer correspondence, no emails sent, no submission-system credentials.

## 5. How to verify

```
python analysis/check_manifest.py     # every file in this package, 0 semantic failures
python analysis/citation_gate.py      # 25/25 DOI + 3/3 arXiv (needs network)
python analysis/phrase_gate.py        # PASS: no unsupported commercial/cost claim
python analysis/phrase_gate.py --selftest  # PASS: the gate still catches the Round-18 P1
sha256sum -c MANIFEST.sha256          # every file in this package
```

`FILELIST.md` lists every file with size and hash. `MANIFEST.sha256` is GNU coreutils format.

## 6. Sensitive-data handling

Cloud instance identifiers in `results/host-records/*.txt` were replaced with
`<redacted: released instance id>`. No credentials, API keys or personal data are included. The
nuScenes data itself is **not** redistributed: only derived per-camera object counts are included.
"""
    (PKG / "README.md").write_text(readme, encoding="utf-8")

    reproduce = f"""# REPRODUCE — rebuild and re-verify both manuscripts

## 1. Toolchain

- Python 3.12+ with numpy, pandas, matplotlib, Pillow (the analysis env used for the paper).
- A TeX distribution providing `pdflatex`, `pdfinfo`, `pdftotext` (MiKTeX on Windows; `pdflatex`
  and `pdftotext` must be on `PATH`).
- ~2 min for a warm rebuild; a few minutes cold.

## 2. Rebuild order (the order matters)

```
python analysis/split_sections.py     # refresh paper/00-*.md … 07-*.md from MANUSCRIPT.md
python analysis/build_conf.py         # ICLT: main_conf.pdf  (writes body2col.tex as a side effect)
python analysis/build_latex.py        # TCE single column: main.pdf
python analysis/build_2col.py         # TCE two column: main2col.pdf  -- must be LAST
```

`build_conf.py` overwrites `body2col.tex`; running it after `build_2col.py` leaves the two-column
build inconsistent. Expected results, taken from the PDFs in this package: `main_conf.pdf`
{pg['main_conf.pdf']} pages, `main.pdf` {pg['main.pdf']} pages, `main2col.pdf` {pg['main2col.pdf']} pages.

## 3. Gates

```
python analysis/check_manifest.py     # every number in the manuscript -> results/*.json
python analysis/citation_gate.py      # resolves every DOI (network) + every arXiv id
python analysis/phrase_gate.py        # no unsupported commercial/cost claim; HARD=0
python analysis/phrase_gate.py --selftest  # the gate still catches the Round-18 P1 sentence
python analysis/similarity_audit.py   # self-overlap + external corpus (cached; network on first run)
python analysis/iclt_status.py --check
```

Expected: manifest PASS (every file in this package, 0 semantic failures); citation gate 25/25 DOI
and 3/3 arXiv; phrase gate PASS with HARD=0 and its self-test PASS; similarity audit positive control PASS.

`phrase_gate.py` is a delivery gate, not a reproduction step: it scans `paper/MANUSCRIPT.md`,
`paper/CONFERENCE.md` and `paper/COVER-LETTER-TCE.md` for commercial, cost, sourcing or procurement
claims (exit 1 on an unqualified one) and for the self-referential pointer sentences removed in
Round 17. Its `--selftest` asserts both directions: the sentence that Round 18 removed must still be
caught, and our own scope statements must not be.

## 4. Figures

```
python analysis/figures.py            # regenerates results/figures/*.pdf
python analysis/fig6_regime.py        # Fig. 5 (regime map + host margin), from results/*.json
```

## 4b. The Round-23 analyses

```
python analysis/regime_boundary.py    # -> results/regime_boundary.{{json,md}}: the regime partition,
                                      #    the scaling fit, the scalar-transfer test, the host margin,
                                      #    the edge's resolution, the workload-statistic convergence
python analysis/detector_workload.py  # -> results/detector_counts.json + detector_workload.md
```

`regime_boundary.py` is self-contained: it reads the measured curves, the joint keyframe workload and
the per-session curves, and writes the two files above. Its first output block is an anchor: the
inversion must reproduce Table 4.2 (297.6 / 262.4 / 218.3 / 174.2 and 250.2 / 199.8) or the run is
wrong.

`detector_workload.py` is the only script in the package with an external dependency. It needs
`ultralytics` and the VisDrone validation split of the companion study, both outside this package, and
it runs on CPU: 548 images, one pass at a 0.01 confidence floor, about five minutes. Its output is
already in `results/detector_records.json` (per-image counts at three thresholds), so the summary can
be recomputed without the dependency by reusing that cache — the script does so automatically unless
`--force` is passed.

Font sizes are fixed in `analysis/figstyle.py` (body 8 pt, ticks 7 pt). Do not shrink the figures
in LaTeX to save space: tick labels were raised to 7 pt on purpose and going below that fails the
readability check recorded in the project's own audit trail.

## 5. Known reproduction limits

- `results/microbench_*.json` are measurements, not simulations: the package can rebuild the PDFs
  and re-verify every derived number, but it cannot re-measure the hosts.
- `citation_gate.py` needs network access to `doi.org` and `export.arxiv.org`. The second channel is
  optional: `export.arxiv.org` answered 403 to this host on 2026-12-02, so the gate falls back to the
  DataCite DOI that arXiv mints for every identifier (`https://api.datacite.org/dois/10.48550/arxiv.<id>`,
  e.g. `10.48550/arxiv.1912.11234`). A reviewer with no arXiv access can therefore still verify the
  three arXiv entries; only `api.datacite.org` is then required.
- The ICLT paper's own 4-page final build does not exist yet; see README §4.
"""
    (PKG / "REPRODUCE.md").write_text(reproduce, encoding="utf-8")
    print("wrote README.md + REPRODUCE.md (hashes computed from the copied files)")


def do_seal() -> int:
    files = sorted(
        p for p in PKG.rglob("*")
        if p.is_file() and p.name not in {"MANIFEST.sha256", "FILELIST.md"}
    )
    rows = [(p.relative_to(PKG).as_posix(), p.stat().st_size, sha256(p)) for p in files]
    (PKG / "MANIFEST.sha256").write_text(
        "".join(f"{h}  {rel}\n" for rel, _, h in rows), encoding="utf-8"
    )
    bad = [rel for rel, _, h in rows if sha256(PKG / rel) != h]
    total = sum(sz for _, sz, _ in rows)
    lines = [
        "# FILELIST — handoff package",
        "",
        f"Sealed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (Asia/Shanghai)",
        f"Files: {len(rows)}   Total: {total:,} B ({total / 1048576:.2f} MiB)",
        "",
        "Hashes are in `MANIFEST.sha256` (GNU coreutils format: `<sha256>  <path>`).",
        "`MANIFEST.sha256` and this file are written last and are therefore not listed in themselves.",
        "",
        "| # | path | bytes | sha256 (first 16) |",
        "|---:|---|---:|---|",
    ]
    lines += [f"| {i} | `{rel}` | {sz:,} | `{h[:16]}` |" for i, (rel, sz, h) in enumerate(rows, 1)]
    lines += ["", f"Verification: {len(rows) - len(bad)}/{len(rows)} hashes re-read and matched."]
    (PKG / "FILELIST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"sealed {len(rows)} files, {total:,} B; verify {len(rows) - len(bad)}/{len(rows)} OK")
    return 1 if bad else 0


def cold_start(tag: str) -> dict:
    """Copy the sealed package to a clean directory and run the gates there."""
    tmp = Path(tempfile.mkdtemp(prefix=f"dsh-coldstart-{tag}-"))
    dst = tmp / PKG.name
    shutil.copytree(PKG, dst, copy_function=shutil.copy2)
    out = {"dir": str(dst), "tag": tag, "gates": {}}
    for script, expect in (("analysis/check_manifest.py", "PASS"), ("analysis/citation_gate.py", "PASS")):
        r = subprocess.run([PY, script], cwd=dst, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=2400)
        stdout = r.stdout or ""
        tail = [ln for ln in stdout.strip().splitlines() if ln.strip()][-3:]
        out["gates"][script] = {"returncode": r.returncode, "tail": tail, "expect": expect}
        print(f"cold start [{tag}] {script}: rc={r.returncode} :: {' | '.join(tail)}")
    return out


def do_zip() -> tuple[Path, int, str]:
    z = PKG.with_suffix(".zip")
    if z.exists():
        z.unlink()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in sorted(PKG.rglob("*")):
            if p.is_file():
                zf.write(p, Path(PKG.name) / p.relative_to(PKG))
    return z, z.stat().st_size, sha256(z)


def main() -> int:
    missing = do_copy()
    write_docs()
    rc = do_seal()
    if rc:
        return rc
    cold = [cold_start("pkg")]
    res = {"role": "Codex-K1-K7-plus-round-2-to-round-23 handoff", "package": str(PKG), "cold_start": cold}
    if "--no-zip" not in sys.argv:
        z, size, h = do_zip()
        print(f"zip: {z}  {size:,} B  {h}")
        res["zip"] = {"path": str(z), "bytes": size, "sha256": h}
    (ROOT / "audit" / "handoff-task22.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("wrote audit/handoff-task22.json")
    ok = all(g["returncode"] == 0 for run in res["cold_start"] for g in run["gates"].values())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
