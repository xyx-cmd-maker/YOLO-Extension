"""fix_joint_s0_text.py — 把 S(0) 修正后的联合负载写回正文。

旧口径（错误）：零帧按 S(1) 计费，jsongreedy 均值 0.811%，代理偏差 7.8-11.5%。
新口径（实测 S(0)=2.70/2.10 µs）：0.7715 / 0.3141 / 0.3231%，代理偏差 0.53/1.74/1.81%。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = [ROOT / "paper" / "MANUSCRIPT.md", ROOT / "paper" / "00-abstract.md",
         ROOT / "paper" / "01-introduction.md", ROOT / "paper" / "04-results.md",
         ROOT / "paper" / "06-limitations.md", ROOT / "paper" / "07-conclusion.md"]

PAIRS = [
    # 均值与区间
    ("0.33–0.81%", "0.31–0.77%"),
    ("0.811%", "0.772%"),
    ("0.783–0.839", "0.742–0.800"),
    ("0.783–0.839%", "0.742–0.800%"),
    ("0.747% against 0.811%", "0.767% against 0.772%"),
    ("0.747%", "0.767%"),
    # 代理偏差：从假象的 7.8-11.5% 改回真实量级
    ("by 7.8–11.5%", "by 0.5–1.8%"),
    ("7.8–11.5%", "0.5–1.8%"),
    ("+7.8% and +1.8%", "+0.5% and +1.8%"),
    ("at +11.5% and +7.8%", "at +1.8% and +1.7%"),
    ("+11.5% and +7.8%", "+1.8% and +1.7%"),
    # 区间与 CI 表述
    ("0.32–0.84%", "0.31–0.77%"),
    ("0.33–0.81% of one core", "0.31–0.77% of one core"),
]


def main() -> None:
    touched = {}
    for path in FILES:
        if not path.exists():
            continue
        t = path.read_text(encoding="utf-8")
        o = t
        n = 0
        for a, b in PAIRS:
            if a in t:
                n += t.count(a)
                t = t.replace(a, b)
        if t != o:
            path.write_text(t, encoding="utf-8")
            touched[path.name] = n
    print(touched)
    for k, v in touched.items():
        assert v > 0
    if not touched:
        raise SystemExit("ABORT: nothing replaced")


if __name__ == "__main__":
    main()
