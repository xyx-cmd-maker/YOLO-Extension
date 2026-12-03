"""fix_p004_m06.py — 关闭 Codex P0-04（DOI 身份）与 M-06（旧 scope 残留）。

P0-04：`10.3390/jimaging12120607` 无法解析（doi.org 404、Crossref 该刊最新到 art. 605）。
       按 Codex 的验收二选一路径，删除 DOI、保留卷期+文章号+出版方 URL，并把
       "every journal and conference entry resolved against Crossref" 改成如实口径。
M-06：把 "one host" 等旧 scope 表述改成两主机口径。

SUPERSEDED 2026-12-03：P0-04 的那一半已经作废。MDPI 于 2026-12-02 存入 Crossref，
`10.3390/jimaging12120607` 现在可解析，参考文献 [18] 已改回正式出版条目（含卷期、
文章号与 DOI）。**不要再跑本脚本的 P0-04 替换**，否则会把"不可解析标识符"的写法装回去。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = [ROOT / "paper" / "MANUSCRIPT.md", ROOT / "paper" / "02-related-work.md",
         ROOT / "paper" / "01-introduction.md", ROOT / "paper" / "05-discussion.md",
         ROOT / "paper" / "07-conclusion.md"]

PAIRS = [
    # ---- P0-04 引用身份 ----
    ("**References (every journal and conference entry resolved against Crossref on 2026-11-29, DOIs as "
     "registered; the two ISO standards were checked at iso.org, which registers no DOI).**",
     "**References (journal and conference entries checked against Crossref on 2026-11-29 where a DOI was "
     "registered; the two ISO standards checked at iso.org, which registers no DOI; the 2026 entry without "
     "a DOI below is cited by volume, issue and article number because its DOI was not yet resolvable at "
     "the time of writing).**"),
    ("J. Imaging, vol. 12, no. 12, art. 607, 2026, doi:10.3390/jimaging12120607.",
     "J. Imaging, vol. 12, no. 12, art. 607, 2026 "
     "(publisher record: https://www.mdpi.com/2313-433X/12/12/607)."),

    # ---- M-06 旧 scope ----
    ("the service curve is measured, but on one host with one Python build",
     "the service curve is measured, but on two server-class hosts with two Python builds"),
]


def main() -> None:
    total = 0
    for p in FILES:
        if not p.exists():
            continue
        t = p.read_text(encoding="utf-8")
        o = t
        for a, b in PAIRS:
            if a in t:
                total += t.count(a)
                t = t.replace(a, b)
        if t != o:
            p.write_text(t, encoding="utf-8")
            print(f"updated {p.name}")
    print("replacements:", total)
    if total == 0:
        raise SystemExit("ABORT: nothing replaced")


if __name__ == "__main__":
    main()
