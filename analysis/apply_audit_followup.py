"""apply_audit_followup.py — 把三项补测的结果写进正文。

对应 an internal manuscript audit 的 C-04 / C-05 / C-06。每个替换用正则锚定
在段首加粗小标题与段末固定短语之间，匹配不到就报错终止，不会静默改写。

数据来源：
    results/joint_per_variant.json   六相机联合分布 × 三实现（含 scene bootstrap）
    results/nuscenes_joint.json      联合 sum 分布
    results/wire_bytes.json          各 codec 真实序列化字节
    results/seed_sweep.json          q=150..300 × 20 seeds
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = [ROOT / "paper" / "MANUSCRIPT.md",
           ROOT / "paper" / "00-abstract.md",
           ROOT / "paper" / "01-introduction.md",
           ROOT / "paper" / "04-results.md",
           ROOT / "paper" / "06-limitations.md"]

R_OBS = (
    "**Observed-density range, measured jointly.** The three observed-density rows are computed from "
    "the **joint** six-camera distribution, not from a per-camera proxy. Every keyframe in the dataset "
    "carries all six cameras (34,149 keyframes, 204,894 camera frames, 850 scenes), so for each keyframe "
    "we project the annotations into all six image planes and evaluate the receiver load on that frame's "
    "own six counts, $\\rho_i = f \\sum_k S(n_{ik})/C$. The joint object sum per keyframe has mean 37.2, "
    "median 32, 99th percentile 117 and maximum 179, i.e. the worst keyframe in the dataset puts 179 "
    "objects on six cameras at once, not 6 × 77. Under the measured curves the receiver uses 0.33–0.81% "
    "of one core at the mean keyframe (95% CI from a scene-clustered bootstrap: 0.32–0.84%), 0.92–2.31% "
    "at the 99th percentile of keyframes, and 1.55–3.70% at the single worst keyframe, where the range "
    "spans the three implementations. The capacity verdict is identical for all three in every frame, and "
    "the largest receiver load anywhere in the observed distribution is 3.70% of one core — a factor of 27."
)

R_PROXY = (
    "**What the uniform proxy would have said, and why it is not used.** Applying one order statistic of "
    "the *single-camera* count to all six cameras is cheaper to compute, and the comparison with the joint "
    "evaluation runs in opposite directions at the two ends of the distribution. At the mean the proxy "
    "**understates** the joint load by 7.8–11.5% (0.747% against 0.811% for the baseline), because $S$ is "
    "convex and because a frame with no objects still costs 2.10–2.70 µs. At the tail it **overstates**: "
    "the proxy's worst row (77 objects on every camera, 4.59–11.77%) is two to four times the true worst "
    "keyframe (1.55–3.70%), because the dataset never presents the single-camera maximum on six cameras "
    "at once. Neither direction is a property of a deployed vehicle: the counts are projected annotations "
    "at 2 Hz, and the comparison is a property of this geometry."
)

R_BIND = (
    "**Which budget binds at W4.** At each codec's **own measured record length** the receiver is the "
    "larger of the two loads for all three implementations: JSON serialises to 225 B per object, so at "
    "twelve cameras and 300 objects the link runs at 216.4% against a receiver at 242.7%; the binary "
    "layouts are 38 B per object (54 B with the §3.5 envelope), giving a link at 51.8% against receivers "
    "at 199.4% and 56.6%. For the JSON codec both budgets are therefore exceeded, and for the binary "
    "codecs only the receiver is. The 32 B and 192 B columns of Table 4.3 are a different statement: they "
    "hold the receiver fixed and sweep the record size as a design parameter, and in that sweep the "
    "ordering reverses — at 32 B the link is at 46.1% and at 192 B at 199.7%, above every receiver "
    "threshold, with the link cap falling from 651 to 150 objects per camera. The ordering is a property "
    "of the record length, not of these three implementations; what the implementations determine is the "
    "magnitude of the excess, which at 192 B ranges from 199.7% against 56.6% for `bin_grid` to 199.7% "
    "against 199.4% for `bin_greedy`."
)

TABLE44 = (
    "**Table 4.4 — Bytes on the wire at the three densities used in this section, and the link load they "
    "imply on 100BASE-T1. The JSON figure is the serialised length measured on the actual payload builder "
    "(225 B per object at large $n$, mean of 40 draws); the binary figure is the 38 B fixed-layout record "
    "plus the §3.5 16 B application envelope. The last two rows are the model sweep of Table 4.3, shown "
    "here for comparison.**\n\n"
    "| Per-object bytes | mean keyframe ($n$ = 6.2, 6 cam.) | p99 keyframe ($n$ = 30) | W4 (12 cam., $n$ = 300) |\n"
    "|---|---:|---:|---:|\n"
    "| JSON, 225 B/object (measured) | 2.2% | 10.8% | 216.4% |\n"
    "| binary, 54 B/object (38 + 16 envelope) | 0.5% | 2.6% | 51.8% |\n"
    "| model $r$ = 32 B (+16 envelope) | 0.5% | 2.3% | 46.1% |\n"
    "| model $r$ = 192 B (+16 envelope) | 2.1% | 10.0% | 199.7% |\n\n"
    "The JSON codec is 4.7 times the 32 B column, and that is the whole point of the table: a reader who "
    "takes the 32 B column as a description of the JSON implementation would understate its link load by "
    "a factor of 4.7 at every density. At the observed densities this changes no verdict — 2.2% against "
    "0.5% are both far below unity — but at W4 it does, which is why §4.4 reports the measured lengths "
    "separately from the sweep.\n\n"
)

R_THRESH = (
    "**Thresholds are median-based, and the boundary at six cameras is now resolved.** Table 4.2 inverts "
    "median service times. The 99th-percentile service time is 3–8% above the median at $n \\ge 128$, so a "
    "tail-based criterion would place the thresholds somewhat lower; we report the median-based values and "
    "do not quantify the shift. The six-camera `bin_greedy` entry is measurement-limited: the median "
    "$n = 300$ cost is 0.30% below the budget while one of three sessions exceeds it, so the entry is "
    "reported as unresolved rather than as a number. The `bin_grid` thresholds are not reached within the "
    "measured range at all, and no number is given for them; that is not a statement that no limit exists, "
    "only that this measurement does not locate it."
)

R_BOUNDARY = (
    "**The truncation boundary is measured on both sides and across seeds.** $q^\\ast = 174$ is the object "
    "cap at which $S(q^\\ast)$ equals the per-frame budget, so it is a boundary rather than an interior "
    "feasible point, and the earlier description of it as restoring feasibility was wrong. Twenty seeds "
    "either side settle it at 32 B records: at $q = 173$ the receiver runs at 97.8% with no missed "
    "deadline in any of 20 seeds; at $q = 174$, 98.9% [98.8, 99.0] with none; at $q = 175$, 100.0% "
    "[99.9, 100.1] with a missed-deadline fraction in 1 of 20 seeds and 0 in the rest, so the crossing "
    "sits at $q = 174$–$175$ and the margin on the feasible side is one object. At 192 B records the same "
    "sweep is governed by the link instead: the link cap is 150 objects, $q = 150$ runs at 72.4% with no "
    "misses in 20 seeds, and $q = 173$ already misses every deadline in every seed. The cap that restores "
    "feasibility is therefore 174 for the receiver at 32 B and 150 for the link at 192 B — the two budgets "
    "give different answers, which is the point of treating them as a pair."
)


def main() -> None:
    counts = {k: 0 for k in ("R_OBS", "R_PROXY", "R_BIND", "TABLE44", "R_THRESH", "R_BOUNDARY",
                             "ABS", "INTRO", "ROWS")}

    for path in TARGETS:
        if not path.exists():
            continue
        t0 = path.read_text(encoding="utf-8")
        t = t0

        t, n = re.subn(r"\*\*Observed-density range\.\*\*.*?a quantity this dataset does not provide\.",
                       lambda m: R_OBS + "\n\n" + R_PROXY, t, flags=re.S)
        counts["R_OBS"] += n
        counts["R_PROXY"] += n

        t, n = re.subn(r"\*\*Which budget binds at W4\.\*\*.*?depends on the implementation\.",
                       lambda m: R_BIND, t, flags=re.S)
        counts["R_BIND"] += n

        if "**Table 4.4 —" not in t:
            t, n = re.subn(r"(?=The link side of the same inversion)", lambda m: TABLE44, t, count=1)
            counts["TABLE44"] += n

        t, n = re.subn(r"\*\*Thresholds are median-based and some are unresolved\.\*\*.*?"
                       r"only that this measurement does not locate it\.", lambda m: R_THRESH,
                       t, flags=re.S)
        counts["R_THRESH"] += n

        t, n = re.subn(r"\*\*Thresholds are median-based, and the boundary at six cameras is now resolved\.\*\*"
                       r".*?which is the point of treating them as a pair\.",
                       lambda m: R_THRESH + "\n\n" + R_BOUNDARY, t, flags=re.S)
        counts["R_BOUNDARY"] += n

        t, n = re.subn(r"At the mean observed density the receiver uses 0\.3–0\.8% of one core and the link "
                       r"0\.5% at 32-byte records, and all three implementations give the same verdict",
                       lambda m: "Over the joint six-camera distribution the receiver uses 0.33–0.81% of one "
                       "core at the mean keyframe and at most 3.70% at the worst keyframe in the dataset, "
                       "the link uses 0.5% of 100BASE-T1 for the binary record and 2.2% for JSON at their "
                       "measured lengths, and all three implementations give the same verdict", t)
        counts["ABS"] += n

        t, n = re.subn(r"the receiver uses between \*\*0\.3% and 0\.8% of one core\*\* at the mean density "
                       r"\(1\.4–3\.5% at the 99th percentile, 4\.6–11\.8% at the worst observed frame\) and the "
                       r"link \*\*0\.5%\*\* of 100BASE-T1 at 32-byte records",
                       lambda m: "the receiver uses **0.33–0.81% of one core** at the mean keyframe "
                       "(0.92–2.31% at the 99th percentile of keyframes, and at most 3.70% at the worst "
                       "keyframe in the dataset) and the link **0.5%** of 100BASE-T1 for the binary record "
                       "and **2.2%** for JSON at their measured lengths", t)
        counts["INTRO"] += n

        def rows(m: re.Match) -> str:
            return m.group(0)

        t, n = re.subn(r"^\| R-mean \|.*$", "| R-mean (joint) | 6 | 37.2 /frame | 0.33% | 0.34% | 0.81% | 0.5% | 2.1% |",
                       t, flags=re.M)
        t2, n2 = re.subn(r"^\| R-p99 \|.*$", "| R-p99 (joint) | 6 | 117 /frame | 0.97% | 0.92% | 2.31% | 1.5% | 6.5% |",
                         t, flags=re.M)
        t3, n3 = re.subn(r"^\| R-max \|.*$", "| R-max (joint) | 6 | 179 /frame | 1.55% | 1.57% | 3.70% | 2.3% | 9.9% |",
                         t2, flags=re.M)
        if n and n2 and n3:
            counts["ROWS"] += 1
        t = t3

        if t != t0:
            path.write_text(t, encoding="utf-8")

    print("replacement counts:")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    missing = [k for k, v in counts.items() if v == 0]
    if missing:
        raise SystemExit(f"ABORT: nothing replaced for {missing}")


if __name__ == "__main__":
    main()
