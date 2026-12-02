"""phrase_gate.py - pre-submission gate for unsupported commercial/cost claims.

Why this exists
---------------
Round-18 (Codex Pack-16) found a P1 that eight earlier rounds of text checks had
missed: the ICLT introduction described the gateway as "the part of the
architecture a programme can make cheap".  This study measures no BOM, sourcing
or procurement cost, and the TCE manuscript already disclaimed exactly that
claim, so the two manuscripts contradicted each other.  None of the existing
gates looked for commercial wording; they check numbers, citations, page counts
and quotation marks.  This gate closes that hole.

Three outcomes per hit
----------------------
HARD       the phrase appears in a sentence with no claim-scope negation before
           it: an unsupported commercial/cost/sourcing claim.  Exit code 1.
DISCLAIMED the phrase appears after a claim-scope negation, e.g. "The paper does
           not claim a product-cost reduction, a deployment benefit or a
           procurement advantage".  That is our scope statement, not a claim.
           Printed as a note; does not fail the gate.
WARN       the bare words "cheap" / "cheaper" outside a vetted allow-list.  Some
           are legitimate measured comparisons; a human must read them.  Exit 0.

Two details that decide whether this gate is useful or useless:

1. The unit is the sentence, not the physical line.  The manuscripts wrap at
   ~100 columns, so a negation can sit at the end of the next wrapped line.
2. The negation must be a *claim-scope* negation and must come before the match.
   A bare "no" is not enough: the original P1 sentence ended with "it needs no
   imager, no lens and no optics", so sentence-wide negation would have hidden
   exactly the sentence this gate exists to catch.  Both behaviours are covered
   by the self-test in `--selftest`.

It also re-checks the self-referential pointer sentences deleted in Round-17
("section 6 states what that ..."), because that style regrows silently.

Exit codes: 0 pass, 1 hard hit, 2 a scan target is missing.
Stdlib only. No network. Deterministic.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TARGETS = [
    "paper/MANUSCRIPT.md",
    "paper/CONFERENCE.md",
    "paper/COVER-LETTER-TCE.md",
]

# --- HARD tiers: unsupported commercial / cost / sourcing claims -------------
TIER1 = [
    (r"\bmake (?:it |the gateway |the system )?cheap\b", "gateway described as cheap to make"),
    (r"\bcheap(?:er)? to (?:build|make|source)\b", "cheap-to-build claim"),
    (r"\bmatters commercially\b", "commercial-motive claim"),
    (r"\bbill of materials\b", "BOM claim"),
    (r"(?<!byte-)\bBOM\b", "BOM claim"),
    (r"\bprocurement\b", "procurement claim"),
    (r"\bprocure\b", "procurement claim"),
    (r"\bsourceable\b", "sourcing claim"),
    (r"\bfixed at sourcing\b", "sourcing claim"),
    (r"\bsourcing cost\b", "sourcing claim"),
    (r"\bcost[- ]reduction\b", "cost-reduction claim"),
    (r"\bcost[- ]saving", "cost-saving claim"),
    (r"\bcost advantage\b", "cost-advantage claim"),
    # "reduce cost" on its own is a *computational* claim in this paper ("a
    # compiled implementation can reduce cost at a given object count"), and it
    # is measured. Only the commercial sense is banned, so the object must be a
    # product one.
    (
        r"\breduce[sd]? (?:the )?(?:product|unit|total|bill-of-materials) costs?\b",
        "cost-reduction claim",
    ),
    (r"\bmodest ECU\b", "unit-cost claim"),
    (r"\bcommercially attractive\b", "commercial-motive claim"),
    (r"\bdeployment benefit\b", "deployment-benefit claim"),
    (r"\bprocurement advantage\b", "procurement claim"),
]

# --- HARD regression checks: pointer sentences removed in Round-17 (L78) -----
REGRESSION = [
    (r"[Ss\u00a7]?\s*\u00a7?\s*\d+\s+states what that", "pointer sentence: 'N states what that ...'"),
    (r"states what that", "pointer sentence: 'states what that ...'"),
    (r"states the bound that follows", "pointer sentence: 'states the bound that follows'"),
    (r"This section reports, in order", "roadmap sentence: 'This section reports, in order'"),
    (r"states the conditions under which", "pointer sentence: 'states the conditions under which'"),
]

# --- WARN tier: bare words worth a human look -------------------------------
TIER2 = [
    (r"\bcheap\b", "bare word 'cheap'"),
    (r"\bcheaper\b", "bare word 'cheaper'"),
]

# Vetted phrases where "cheaper" is a measured implementation comparison.
ALLOW = [
    "is cheaper at a given object count",
    "measured and is cheaper",
    "would plausibly be cheaper",
    "is cheaper on the AMD64",
    "cheaper on the AMD64 and cloud Arm64 hosts",
    "cheaper at a given object count",
    "a compiled receiver with a fixed layout would plausibly be cheaper",
]

# A claim-scope negation, matched only in the text *before* the hit.
CLAIM_SCOPE_NEG = re.compile(
    r"(?:does|do|did|is|are|was|were)\s+not\s+(?:claim|measure|report|quantify|estimate)"
    r"|not\s+a\s+(?:product|deployment|procurement|cost|commercial)"
    r"|no\s+evidence"
    r"|rather\s+than\s+(?:a\s+)?(?:claim|product|cost)"
    r"|without\s+(?:claiming|measuring)",
    re.I,
)
NEG_WINDOW_BEFORE = 200

# A logical line runs until a paragraph break or a sentence-final punctuation.
SENTENCE_END = re.compile(r"[.!?:]\s*$")


def logical_lines(text: str) -> list[tuple[int, str]]:
    """Merge wrapped physical lines into sentences, keeping the first line number."""
    out: list[tuple[int, str]] = []
    buf, start = "", 0
    for i, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            if buf:
                out.append((start, buf))
                buf = ""
            continue
        if not buf:
            start = i
        buf = (buf + " " + raw).strip()
        if SENTENCE_END.search(raw):
            out.append((start, buf))
            buf = ""
    if buf:
        out.append((start, buf))
    return out


def find(lines: list[tuple[int, str]], patterns) -> tuple[list, list]:
    hard, disclaimed = [], []
    for lineno, sentence in lines:
        for pat, label in patterns:
            m = re.search(pat, sentence)
            if not m:
                continue
            before = sentence[max(0, m.start() - NEG_WINDOW_BEFORE) : m.start()]
            if CLAIM_SCOPE_NEG.search(before):
                disclaimed.append((lineno, label, sentence[:150]))
            else:
                hard.append((lineno, label, sentence[:150]))
    return hard, disclaimed


def allowed(sentence: str) -> bool:
    return any(a in sentence for a in ALLOW)


def selftest() -> int:
    """Both directions must hold: the real P1 fails, our disclaimers pass."""
    cases = [
        (
            "P1-original",
            "The arrangement matters commercially because the gateway is the part of the "
            "architecture a programme can make cheap: it needs no imager, no lens and no "
            "optics, only a link and a core.",
            True,
        ),
        (
            "disclaimer",
            "The paper does not claim a product-cost reduction, a deployment benefit or a "
            "procurement advantage; those would require evidence this study does not collect.",
            False,
        ),
        (
            "pointer-sentence",
            "Two caveats bound these counts, and section 6 states what that assumption costs.",
            True,
        ),
    ]
    failures = 0
    for name, sentence, expect_hard in cases:
        hard, disc = find([(1, sentence)], TIER1 + REGRESSION)
        got = bool(hard)
        ok = got == expect_hard
        failures += 0 if ok else 1
        print(f"{name:18s} hard={[h[1] for h in hard]} expected_hard={expect_hard} -> {'ok' if ok else 'WRONG'}")
    print("selftest:", "PASS" if failures == 0 else f"FAIL ({failures} case(s))")
    return 0 if failures == 0 else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()

    missing = [t for t in TARGETS if not (ROOT / t).exists()]
    if missing:
        print("MISSING TARGETS: " + ", ".join(missing))
        return 2

    hard_all: list[tuple[str, int, str, str]] = []
    disc_all: list[tuple[str, int, str, str]] = []
    warn_all: list[tuple[str, int, str, str]] = []

    for rel in TARGETS:
        lines = logical_lines((ROOT / rel).read_text(encoding="utf-8"))
        hard, disc = find(lines, TIER1 + REGRESSION)
        hard_all += [(rel, i, lbl, ctx) for i, lbl, ctx in hard]
        disc_all += [(rel, i, lbl, ctx) for i, lbl, ctx in disc]
        for lineno, sentence in lines:
            if allowed(sentence):
                continue
            for pat, label in TIER2:
                if re.search(pat, sentence):
                    warn_all.append((rel, lineno, label, sentence[:150]))

    for rel, i, label, ctx in hard_all:
        print(f"[HARD  ] {rel}:{i}  {label}\n         {ctx}")
    for rel, i, label, ctx in disc_all:
        print(f"[note:disclaimed] {rel}:{i}  {label}  (claim-scope negation before the phrase)")
    for rel, i, label, ctx in warn_all:
        print(f"[warn  ] {rel}:{i}  {label}\n         {ctx}")

    print()
    print(
        f"scanned {len(TARGETS)} files | HARD={len(hard_all)} | "
        f"disclaimed(ok)={len(disc_all)} | warn={len(warn_all)}"
    )
    if hard_all:
        print("result: FAIL - an unsupported commercial/cost/sourcing claim is asserted")
        return 1
    print("result: PASS - every commercial/cost phrase is absent or explicitly disclaimed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
