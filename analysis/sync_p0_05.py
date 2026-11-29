"""sync_p0_05.py — 把 P0-05 的文本一致性修正一次性打到 paper/ 下全部 Markdown 副本。

背景：`paper/MANUSCRIPT.md` 是唯一权威源（build_latex.py 只读它），
但 `00-abstract.md`…`07-conclusion.md` 是同样内容的分节副本，容易与主稿分歧。
本脚本对**所有** paper/*.md 施加同一组字面替换，并在结束后断言旧串零命中。

用法：python analysis/sync_p0_05.py [--apply]
不带 --apply 时只做 dry-run 报告。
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

# (旧串, 新串, 期望在 MANUSCRIPT.md 中出现的次数)
REPL: list[tuple[str, str, int]] = [
    # --- 范围表述：单主机 → 两主机 ---
    (
        "on one host under one protocol,",
        "on two server-class hosts under one protocol,",
        1,
    ),
    (
        "The measurements are of three Python implementations on one AMD64 host;",
        "The measurements are of three Python implementations, on one AMD64 host and a "
        "replicated ARM64 host;",
        1,
    ),
    (
        "the service curve is measured, but on one host with three Python implementations, "
        "and there is no embedded validation.",
        "the service curve is measured, but on two server-class hosts with three Python "
        "implementations, and there is no embedded validation.",
        1,
    ),
    (
        "W4 is a stress construction tested on three Python implementations on one host.",
        "W4 is a stress construction tested on three Python implementations on one AMD64 "
        "host, replicated on one ARM64 host.",
        1,
    ),
    (
        "The receiver costs characterise three reference implementations on one host;",
        "The receiver costs characterise three reference implementations on two "
        "server-class hosts;",
        1,
    ),
    (
        "The three variants bracket the cost of a minimal pipeline on one host by 2.4–4.3×",
        "The three variants bracket the cost of a minimal pipeline on one AMD64 host by "
        "2.4–4.3×",
        1,
    ),
    # --- 空帧：不得写 "minimum of one object" ---
    (
        "Every generator in this paper therefore emits one message per camera per frame, "
        "with a minimum of one object, and the empty-frame cost is charged explicitly "
        "wherever raw object counts are used.",
        "Every generator in this paper therefore emits one message per camera per frame, "
        "including the 18.18% of camera frames whose object list is empty; those frames are "
        "charged the measured empty-message cost rather than the first positive measurement "
        "knot, and the uniform proxy of \u00a74.4 is likewise evaluated at the continuous mean "
        "object count without rounding.",
        1,
    ),
    # --- FOV 解释：与 Results 的 duplicated-minus-unseen 口径统一 ---
    (
        "the 104,859 surplus (9.0% of the annotations) are duplicate counts caused by "
        "field-of-view overlap between adjacent cameras, which is the physically correct "
        "behaviour of a per-camera object list rather than an error.",
        "the 104,859 surplus (9.0% of the annotations) is the net excess of duplicated over "
        "unseen instances across camera frusta \u2014 in an audit of 2,000 keyframes no "
        "annotation projected into three or more cameras, 9.1% into exactly two and 1.2% "
        "into none \u2014 which is the behaviour of a per-camera object list rather than a "
        "counting error.",
        1,
    ),
    # --- q*：确定性口吻 → observed-frequency 口吻；绑定相机数与实现 ---
    (
        "The largest cap that keeps every seed within budget is therefore 174",
        "The largest tested cap at which no miss was observed in any of the 20 seeds is "
        "therefore 174",
        1,
    ),
    (
        "$q^\\ast = 174$ is the object cap at which $S(q^\\ast)$ equals the per-frame budget,",
        "$q^\\ast = 174$ is the object cap at which $S(q^\\ast)$ equals the per-frame "
        "receiver budget at twelve cameras under the baseline implementation,",
        1,
    ),
    # --- §5：把 uniform-proxy 的尾部数字换成 joint 口径 ---
    (
        "At the per-camera densities observed in the dataset, applied uniformly across six "
        "cameras, the margin is not marginal: the receiver sits between 0.3% and 11.8% of "
        "one core across the mean, the 99th percentile and the worst observed frame, and "
        "the link between 0.5% and 5.9% of 100BASE-T1.",
        "At the per-camera densities observed in the dataset, evaluated on the joint "
        "six-camera keyframe distribution, the margin is not marginal: the receiver sits "
        "between 0.31% and 3.70% of one core across the mean, the 99th percentile and the "
        "worst observed frame, and the link between 0.5% and 6.7% of 100BASE-T1.",
        1,
    ),
    (
        "and still about 8.5× at the worst observed frame.",
        "and still about 27× at the worst observed frame.",
        1,
    ),
    # --- 结论：uniform → joint ---
    (
        "At the mean per-camera density observed in a public six-camera dataset, applied "
        "uniformly across six cameras, the receiver uses under 1% of one core",
        "At the mean per-camera density observed in a public six-camera dataset, evaluated "
        "over the joint six-camera keyframe distribution, the receiver uses under 1% of one "
        "core",
        1,
    ),
]

# 施加后必须零命中的残留旧串
FORBIDDEN = [
    "on one host under one protocol",
    "three Python implementations on one AMD64 host;",
    "on one host with three Python implementations",
    "on three Python implementations on one host",
    "reference implementations on one host",
    "a minimal pipeline on one host",
    "with a minimum of one object",
    "caused by field-of-view overlap",
    "keeps every seed within budget",
    "applied uniformly across six cameras",
    "between 0.3% and 11.8%",
    "about 8.5× at the worst observed frame",
]


def main() -> None:
    apply = "--apply" in sys.argv
    files = sorted(glob.glob(os.path.join(PAPER, "*.md")))
    ms = os.path.join(PAPER, "MANUSCRIPT.md")
    ms_text = io.open(ms, encoding="utf-8").read()

    # 先验证每条替换在权威源里存在且次数正确
    print("=== 预检（MANUSCRIPT.md） ===")
    bad = 0
    for old, new, want in REPL:
        got = ms_text.count(old)
        flag = "OK " if got == want else "FAIL"
        if got != want:
            bad += 1
        print(f"  [{flag}] want={want} got={got}  {old[:62]!r}")
    if bad:
        print(f"\n预检失败 {bad} 条；未写入。")
        raise SystemExit(1)

    touched = []
    for p in files:
        t = io.open(p, encoding="utf-8").read()
        orig = t
        n_total = 0
        for old, new, _ in REPL:
            c = t.count(old)
            if c:
                t = t.replace(old, new)
                n_total += c
        if t != orig:
            touched.append((os.path.basename(p), n_total))
            if apply:
                with io.open(p, "w", encoding="utf-8", newline="") as f:
                    f.write(t)

    print("\n=== 将修改的文件 ===")
    for name, n in touched:
        print(f"  {name}: {n} 处")

    if not apply:
        print("\n(dry-run：未写入。加 --apply 执行)")
        return

    print("\n=== 残留检查 ===")
    left = 0
    for p in files:
        t = io.open(p, encoding="utf-8").read()
        for s in FORBIDDEN:
            if s in t:
                left += 1
                print(f"  REMAINS in {os.path.basename(p)}: {s!r}")
    print(f"  残留 {left} 处")
    raise SystemExit(1 if left else 0)


if __name__ == "__main__":
    main()
