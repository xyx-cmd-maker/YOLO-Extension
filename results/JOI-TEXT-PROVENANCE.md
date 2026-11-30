# JoI prior-work text: which file to use, and why

Two text files in this directory come from the same document: the accepted
Journal of Imaging manuscript *"Fixed-Budget Reallocation in YOLO Detection: An
Oracle Diagnostic of Worst-Image Recall"* (accepted 2026-11-24, 21 pages).

| File | Bytes | Status |
|---|---:|---|
| `joi_accepted_text.txt` | 167,633 | **Use this one.** `pdftotext -layout source/current-paper.pdf`, 2026-11-30. Clean text. |
| `joi_proof_text.txt` | 96,121 | **Reading only. Do not use for n-gram work.** Same 21-page document, earlier extraction, with systematic glyph substitutions. |

## What is wrong with `joi_proof_text.txt`

It is not corrupt and it is not unreadable — a human or a model can read it
straight through. But a fixed set of glyphs was replaced by numeric codes during
extraction, so the byte stream differs from the document's actual characters:

| Code in the file | Actual character | Example |
|---|---|---|
| `002` | `fi` / `fl` ligature | `veri002ed` = "verified", `002nal` = "final" |
| `050` / `051` | `(` / `)` | `050accessed on 14 November 2026051` |
| `223` / `224` | em dash | `Any 223zero gain224` |
| `226` | en dash | `10 226 14 November` |
| `006` | `±` | — |

Roughly 6% of characters are affected. **Every word containing a ligature is
destroyed** as a token, and every parenthesised span breaks. That is fatal for
exact n-gram matching and harmless for reading, which is exactly how the two files
should be divided.

## Consequence for the recorded overlap figure

An earlier note in this project recorded **0 shared 8-grams, 0.0%** between the
TCE manuscript and the JoI paper (`results/selfoverlap_joi.json`). That figure was
an artefact of the substitutions above: `verified`, `specified`, `final`,
`(CC BY)`, dates and dash-joined clauses all failed to match themselves.

Recomputed against the clean extraction, still exact-normalised 8-grams:

| pair | scope | shared 8-grams | % of left | % of right |
|---|---|---:|---:|---:|
| TCE ~ JoI | full | 51 | 0.446% | 0.381% |
| TCE ~ JoI | body only | 45 | 0.418% | 0.336% |
| TCE ~ JoI | full, 12-gram | 14 | 0.122% | 0.104% |
| TCE ~ JoI | full, 20-gram | 0 | 0.000% | 0.000% |

The 45 body-level matches are declaration boilerplate ("the output and take full
responsibility for the") and the JoI numbers this paper is obliged to report
("test-dev the worst-image change is 0.000 for both"). No 20-word sequence is
shared. `selfoverlap_current.json` holds the current numbers; regenerate with
`python audit/_overlap2.py` (shipped as `audit/overlap_ngram.py` in the handoff
package).

## The accepted proof carries a placeholder DOI

Every page footer of `source/current-paper.pdf` reads:

```
https://doi.org/10.3390/jimaging1010000
```

`jimaging1010000` is a template placeholder, not a registered identifier: the DOI
handle API answers `responseCode 100` (handle not found), and Crossref has no
record of the article under either that pattern or the previously cited
`10.3390/jimaging12120607`. A Crossref bibliographic search on the paper's title
returns only the Preprints.org record. **No real DOI for this paper was known on
2026-11-30**, and its volume / issue / article number could not be observed
anywhere in the proof.

Reference [18] was therefore rewritten to cite the journal version as "in press"
with no volume, issue, article number or DOI, and to carry the Preprints.org
record — the only resolvable public identifier for this work today — alongside it:

```
[18] Y. Xia and Z. Zeng, "Fixed-Budget Reallocation in YOLO Detection: An Oracle
Diagnostic of Worst-Image Recall," J. Imaging, 2026, in press. Preprint:
"Fixed-Budget Reallocation Changes the Worst-Performing Image in YOLO Detection:
Evidence from Six Validation Runs," Preprints.org, 2026,
doi: 10.20944/preprints202611.1810.v1.
```

When MDPI assigns and registers the final DOI, restore the published form and
retire this note. `analysis/citation_gate.py` checks every cited DOI and arXiv
identifier in the manuscript and is the tool that caught the original defect: the
old DOI appeared in no DOI registry, and `results/crossref_check.json` never
contained it, so nothing had ever failed.
