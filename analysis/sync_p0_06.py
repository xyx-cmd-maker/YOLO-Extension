"""sync_p0_06.py — P0-06：把稿件统一定位为 pre-hardware capacity audit。

外部审计（CODEX P0-06）判定：稿件没有任何产品 / ECU / 目标 SoC 证据，
却以"某网关的容量判据"自居，语义落差会在审稿时被抓住。修法是**一致地降级**：
标题、摘要、引言、结论四处同时说明这是"目标硬件选定之前的容量审计"。

注意：这是**下调**主张强度，不是调整措辞。若用户否决，需整体回退本文件的全部替换。

用法：python analysis/sync_p0_06.py [--apply]
"""

from __future__ import annotations

import glob
import io
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAPER = os.path.join(ROOT, "paper")

TITLE_OLD = ("# When Does an Object-List Gateway Run Out of Budget? A Joint "
             "Link-and-Receiver Capacity Criterion for Multi-Camera Perception")
TITLE_NEW = ("# When Does an Object-List Gateway Saturate? A Pre-Hardware "
             "Link-and-Receiver Capacity Audit for Multi-Camera Perception")

REPL: list[tuple[str, str]] = [
    # 摘要首句：先给 pre-hardware 定位
    (
        "When a vehicle's cameras emit object lists rather than video, each camera sends a "
        "per-frame list of detections to a gateway that deserialises, associates and fuses "
        "them.",
        "Before target hardware is selected, we provide an auditable procedure for deciding "
        "whether a multi-camera object-list gateway is limited first by its link budget or "
        "by its receiver budget. When a vehicle's cameras emit object lists rather than "
        "video, each camera sends a per-frame list of detections to a gateway that "
        "deserialises, associates and fuses them.",
    ),
    # 摘要收尾：显式边界
    (
        "Capacity is therefore a property of workload, link and implementation jointly, and "
        "a stated criterion makes that dependence checkable rather than assumed.",
        "Capacity is therefore a property of workload, link and implementation jointly, and "
        "a stated criterion makes that dependence checkable rather than assumed. The result "
        "is a pre-hardware design audit, not a deployment or automotive-qualification claim.",
    ),
    # 引言范围段：把贡献定性为 pre-hardware
    (
        "and that the decision's sensitivity to the receiver implementation can be measured "
        "rather than assumed.",
        "and that the decision's sensitivity to the receiver implementation can be measured "
        "rather than assumed. The claim is deliberately a pre-hardware one: it tells a design "
        "programme how to settle the capacity question before hardware exists, not how a "
        "particular ECU will behave once it does.",
    ),
    # 结论收尾：与摘要边界一致
    (
        "The criterion is portable because its structure is an accounting identity; the "
        "numbers are not, and the paper states the conditions under which each was obtained.",
        "The criterion is portable because its structure is an accounting identity; the "
        "numbers are not, and the paper states the conditions under which each was obtained. "
        "What the evidence supports is a pre-hardware capacity audit: it settles whether a "
        "stated design is feasible before target hardware is selected, and it identifies the "
        "receiver cost curve on the target SoC as the measurement that would close the "
        "remaining gap.",
    ),
]


def main() -> None:
    apply = "--apply" in sys.argv
    ms = os.path.join(PAPER, "MANUSCRIPT.md")
    text = io.open(ms, encoding="utf-8").read()

    print("=== 预检（MANUSCRIPT.md） ===")
    problems = 0
    n = text.count(TITLE_OLD)
    print(f"  [{'OK ' if n == 1 else 'FAIL'}] title count={n}")
    problems += (n != 1)
    for old, _ in REPL:
        c = text.count(old)
        print(f"  [{'OK ' if c == 1 else 'FAIL'}] count={c}  {old[:60]!r}")
        problems += (c != 1)
    if problems:
        print(f"\n预检失败 {problems} 项；未写入。")
        raise SystemExit(1)

    files = sorted(glob.glob(os.path.join(PAPER, "*.md")))
    touched = []
    for p in files:
        t = io.open(p, encoding="utf-8").read()
        orig = t
        k = 0
        if TITLE_OLD in t:
            t = t.replace(TITLE_OLD, TITLE_NEW)
            k += 1
        for old, new in REPL:
            if old in t:
                t = t.replace(old, new)
                k += 1
        if t != orig:
            touched.append((os.path.basename(p), k))
            if apply:
                with io.open(p, "w", encoding="utf-8", newline="") as f:
                    f.write(t)

    print("\n=== 将修改的文件 ===")
    for name, k in touched:
        print(f"  {name}: {k} 处")
    if not apply:
        print("\n(dry-run：未写入。加 --apply 执行)")
        return

    print("\n=== 校验 ===")
    chk = io.open(ms, encoding="utf-8").read()
    ok = (TITLE_OLD not in chk) and (TITLE_NEW in chk)
    print(f"  旧标题清零: {TITLE_OLD not in chk}")
    print(f"  新标题就位: {TITLE_NEW in chk}")
    print(f"  pre-hardware 出现次数: {chk.lower().count('pre-hardware')}")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
