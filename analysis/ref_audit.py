"""ref_audit.py — 参考文献孤儿条目审计（M-04 的可执行部分）。

对每条参考文献取首个作者姓氏，统计它在正文（参考文献之前）出现的次数；
0 次即"从未被正文引用"。IEEE 编号制不允许这种条目。
"""

from __future__ import annotations

import re
from pathlib import Path

P = Path(__file__).resolve().parent.parent / "paper" / "MANUSCRIPT.md"


def main() -> None:
    t = P.read_text(encoding="utf-8")
    i = t.index("**References (")
    body, refs = t[:i], t[i:]
    entries = [l[2:].strip() for l in refs.split("\n") if l.startswith("- ")]
    print(f"entries: {len(entries)}")
    orphans = []
    for e in entries:
        m = re.match(r"(?:[A-Z]\.\s*)*([A-Z][A-Za-z\-]+)", e)
        key = m.group(1) if m else e[:12]
        n = len(re.findall(re.escape(key), body, re.I))
        mark = "" if n else "   <-- ORPHAN"
        print(f"  {key:<18} body mentions: {n}{mark}")
        if not n:
            orphans.append((key, e))
    print(f"\norphans: {len(orphans)}")
    for k, e in orphans:
        print(f"  [{k}] {e[:110]}")


if __name__ == "__main__":
    main()
