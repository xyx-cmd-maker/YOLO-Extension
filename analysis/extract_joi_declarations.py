"""extract_joi_declarations.py — 从 JoI 校样文本里取出声明部分的原文。

用于把 Funding / COI / Author Contributions 照抄到 follow-on 论文，
避免由 the author 代写（这些只能作者确认）。
"""

from __future__ import annotations

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "results", "joi_proof_text.txt")

MARKERS = [
    "Author Contributions",
    "Funding",
    "Institutional Review Board",
    "Informed Consent",
    "Data Availability",
    "Conflicts of Interest",
    "Acknowledgments",
]


def main() -> None:
    with open(PATH, encoding="utf-8", errors="replace") as f:
        t = f.read()
    t = re.sub(r"\s+", " ", t)
    print(f"chars={len(t)}")
    for m in MARKERS:
        i = t.find(m)
        print(f"\n=== {m} @ {i} ===")
        if i >= 0:
            print(t[i:i + 520])


if __name__ == "__main__":
    main()
