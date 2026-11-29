"""Apply the text-level P0 corrections raised by an internal manuscript audit.

Every replacement is exact-match and asserted: the script aborts if an old
string is missing or if a replacement count differs from expectation, so it
cannot silently rewrite the manuscript.

Fixes:
  F1  intro: "other two do not reach their threshold at all" -> bin_greedy unresolved
  F2  conclusion: same claim
  F3  methods: "all three share the same association code" -> only json/bin_greedy do
  F4  results: grid faster at n<=4 (not only n==1), matches the Discussion
  F5  discussion: "roughly three orders of magnitude" -> 130-320x (2.0-2.5 orders)
  F6  discussion: binary "about a third at small object counts" -> 0.35-0.46 at n=4..16
  F7  results: broken duplicated clause on Fig. S2
  F8  related work: "all entries resolved against Crossref" -> journal/conf only
  F9  results: q*=174 "returns to feasibility" -> capacity boundary
  F10 methods: remove leaked Chinese draft-status block from the section heading
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = [
    ROOT / "paper" / "MANUSCRIPT.md",
    ROOT / "paper" / "01-introduction.md",
    ROOT / "paper" / "02-related-work.md",
    ROOT / "paper" / "03-methods.md",
    ROOT / "paper" / "04-results.md",
    ROOT / "paper" / "05-discussion.md",
    ROOT / "paper" / "07-conclusion.md",
]

FIXES = [
    ("F1",
     "and the other two implementations do not reach their threshold within the measured range at all.",
     "and the other two do not pass it before the 300-object limit of the measured range: "
     "`bin_greedy` sits at that limit (unresolved), and `bin_grid` remains 72% below the budget there."),
    ("F2",
     "while the two binary implementations do not reach their threshold within the measured range.",
     "while the two binary implementations do not pass it before the 300-object limit of the "
     "measured range."),
    ("F3",
     "All three share the **same** association and update code and the same track container, so the "
     "differences are attributable to the two named factors.",
     "All three share the same update code and track container, and `json_greedy` and `bin_greedy` "
     "also share the same association code; `bin_grid` replaces the association step with the spatial "
     "hash. The differences are therefore attributable to the two named factors."),
    ("F4",
     "the spatial grid is faster than the greedy association at $n = 1$ (4.8 against 9.5 µs) and at "
     "$n \\ge 64$, but slower in between (42.3 against 34.0 µs at $n=16$), so neither ordering holds "
     "across the range.",
     "the spatial grid is faster than the greedy association at $n \\le 4$ (4.8 against 9.5 µs at "
     "$n=1$; 11.9 against 13.9 µs at $n=4$) and from $n = 64$ upward, but slower in the 8-32 range "
     "(42.3 against 34.0 µs at $n=16$), so neither ordering holds across the range."),
    ("F5",
     "which is roughly three orders of magnitude at the mean density and still about 8.5× at the "
     "worst observed frame.",
     "which is a factor of 130-320 at the mean density (two to two and a half orders of magnitude) "
     "and still about 8.5× at the worst observed frame."),
    ("F6",
     "The binary codec cuts the per-message cost to about a third at small object counts.",
     "The binary codec cuts the per-message cost to 0.35-0.46 of the JSON cost between $n = 4$ and "
     "$n = 16$ (0.64 at $n = 1$, where fixed interpreter overheads dominate)."),
    ("F7",
     "The assumed-cost sweep, which varies the per-object cost rather than using the measured curve; "
     "rather than using the measured curve, is reported as Fig. S2 and is not used as evidence in "
     "this section.",
     "The assumed-cost sweep, which varies the per-object cost rather than using the measured curve, "
     "is reported as Fig. S2 and is not used as evidence in this section."),
    ("F8",
     "**References (all entries resolved against Crossref on 2026-11-29; DOIs as registered).**",
     "**References (every journal and conference entry resolved against Crossref on 2026-11-29, DOIs "
     "as registered; the two ISO standards were checked at iso.org, which registers no DOI).**"),
    ("F9",
     "returns the twelve-camera baseline receiver to feasibility.",
     "brings the twelve-camera baseline receiver exactly to the capacity boundary, since $S(q^\\ast)$ "
     "equals the per-frame budget; values below $q^\\ast$ are the feasible side."),
]

HEADING_RE = (
    r"# 3\. System Model and Methods[^\n]*\n\n"
    r"> \*\*状态：\*\*[^\n]*\n"
    r"> \*\*证据等级：\*\*[^\n]*\n"
    r"> \*\*禁止措辞：\*\*[^\n]*\n\n---\n\n"
)


def main() -> None:
    import re

    hits = {k: 0 for k, _, _ in FIXES}
    hits["F10"] = 0
    changed = []

    for path in TARGETS:
        if not path.exists():
            continue
        original = path.read_text(encoding="utf-8")
        text = original

        for key, old, new in FIXES:
            n = text.count(old)
            if n:
                assert n == 1, f"{path.name}: {key} matched {n} times, refusing to guess"
                text = text.replace(old, new)
                hits[key] += 1

        new_text, n_head = re.subn(HEADING_RE, "# 3. System Model and Methods\n\n", text)
        if n_head:
            assert n_head == 1, f"{path.name}: heading block matched {n_head} times"
            hits["F10"] += 1
            text = new_text

        if text != original:
            path.write_text(text, encoding="utf-8")
            changed.append((path.name, len(text) - len(original)))

    print("replacement counts per fix (files touched):")
    for key, _, _ in FIXES:
        print(f"  {key}: {hits[key]}")
    print(f"  F10: {hits['F10']}")
    print("\nfiles written:")
    for name, delta in changed:
        print(f"  {name}  ({delta:+d} chars)")

    missing = [k for k, v in hits.items() if v == 0]
    if missing:
        raise SystemExit(f"ABORT: no replacement for {missing}")


if __name__ == "__main__":
    main()
