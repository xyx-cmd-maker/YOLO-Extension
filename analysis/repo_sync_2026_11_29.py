"""repo_sync_2026_11_29.py — 统一仓库里与当前结论冲突的旧表述。

只改「会被下一次执行者当成现行事实」的地方；历史决策文档用 SUPERSEDED 横幅
标注，不改写当年的记录（改写历史等于伪造过程）。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LEDGER = ROOT / "docs" / "CLAIM-EVIDENCE-LEDGER.md"
RESULTS04 = ROOT / "docs" / "RESULTS-04-IMPLEMENTATION-BRACKET.md"
HANDOFF = ROOT / "HANDOFF.md"
MEMO = ROOT / "DECISION_MEMO.md"

E15_NEW = (
    "| **E15** | §4.4 观测密度行是**逐 keyframe 联合评估**（34,149 keyframe × 6 相机，850 scene），"
    "不再是每相机同一 $n$ 的均匀代理 | 联合均值 0.811% [0.783, 0.839]（baseline，scene bootstrap 1000 次）、"
    "联合 p99 2.307%、最坏帧 3.703%；uniform 代理 0.747%，**低估 8.6%** | Measured (joint) + bootstrap | "
    "**B+** | `results/nuscenes_joint.npz` + `results/joint_per_variant.json` | 必写 \"joint per-keyframe\"；"
    "不得再把 uniform proxy 当主口径 |"
)

R04_OLD_RE = re.compile(r"^> \*\*在约 100 对象/相机以上，判决由实现决定\*\*.*$", re.M)
R04_NEW = (
    "> **判决由实现决定，但不能定位到一个对象数阈值**：同一个 12×300 包络在三种实现下是 "
    "**56.6% / 199.4% / 242.7%**——\"只用一半\"与\"超容 2.4 倍\"同时成立。"
    "W2（100/相机）与 W3（200/相机）对三者都可行，所以数据里**没有**\"约 100 对象/相机的分界\"；"
    "阈值只相对于相机数与实现存在（见 `paper/04-results.md` 表 4.2）。"
)

BANNER_HANDOFF = (
    "\n> **SUPERSEDED（2026-11-29）：** 本文是 2026-11-26 的交接快照，其中 "
    "\"Fixed-Payload Detection-Message Scheduling\" 主线已被 Gate-0 算术证伪（D-004/D-009）。"
    "当前状态见 `README.md` 与 `paper/MANUSCRIPT.md`。\n"
)

BANNER_MEMO = (
    "\n> **SUPERSEDED（2026-11-29）：** 本文是 2026-11-26 的选刊/路线备忘，其中工作标题与 "
    "\"fixed-payload scheduler\" 主张已退役。保留原文以记录决策过程；现行结论见 `README.md`、"
    "`paper/MANUSCRIPT.md` 与 `docs/DECISION-LOG.md`（D-022 起）。\n"
)


def main() -> None:
    out = {}

    t = LEDGER.read_text(encoding="utf-8")
    t2, n = re.subn(r"^\| \*\*E15\*\* \|.*$", E15_NEW, t, flags=re.M)
    assert n == 1, f"E15 row matched {n} times"
    LEDGER.write_text(t2, encoding="utf-8")
    out["E15"] = 1

    t = RESULTS04.read_text(encoding="utf-8")
    t2, n = R04_OLD_RE.subn(R04_NEW, t)
    assert n == 1, f"RESULTS-04 claim matched {n} times"
    RESULTS04.write_text(t2, encoding="utf-8")
    out["R04"] = 1

    for path, banner, key in ((HANDOFF, BANNER_HANDOFF, "handoff"),
                              (MEMO, BANNER_MEMO, "memo")):
        t = path.read_text(encoding="utf-8")
        if "SUPERSEDED（2026-11-29）" in t:
            out[key] = "already"
            continue
        lines = t.split("\n")
        assert lines[0].startswith("# "), f"{path.name}: unexpected first line"
        t2 = lines[0] + "\n" + banner + "\n".join(lines[1:])
        path.write_text(t2, encoding="utf-8")
        out[key] = 1

    print(out)


if __name__ == "__main__":
    main()
