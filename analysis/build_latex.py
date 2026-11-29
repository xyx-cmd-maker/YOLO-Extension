"""build_latex.py — 把 paper/MANUSCRIPT.md 转成可编译的 LaTeX 并出 PDF。

用法：python analysis/build_latex.py
产物：paper/latex/main.tex, body.tex, figures.tex, main.pdf, main.log

说明（诚实标注）：本轮用 IEEEtran 的**单栏**排版，因为 pandoc 把管道表转成
longtable，而 longtable 在双栏里不合法。单栏 PDF 用于校对内容与公式；双栏
投稿版仍需把表改成 table*+tabular，属未完成项。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "paper" / "MANUSCRIPT.md"
OUT = ROOT / "paper" / "latex"
FIGDIR = ROOT / "results" / "figures"

UNI = [("µ", r"\textmu{}"), ("×", r"$\times$"), ("≥", r"$\ge$"), ("≤", r"$\le$"),
       ("≈", r"$\approx$"), ("±", r"$\pm$"), ("→", r"$\to$"), ("…", r"\ldots{}"),
       ("§", r"\S{}"), ("\u00a0", " "),
       ("✓", r"$\checkmark$"), ("○", r"$\circ$"), ("✗", r"$\times$"),
       ("●", r"$\bullet$"), ("−", r"$-$"), ("∗", r"$*$")]

FIGURES = [
    ("fig1", "fig1_link_util", "Link capacity on 100BASE-T1 as a function of the per-record payload, "
     "for three camera counts. The caps are 1,302 objects per camera at six cameras and 651 at twelve "
     "for 32-byte records, falling to 300 and 150 at 192 bytes; the receiver-side thresholds of "
     "Table~4.2 are placed on the same axis, which is what makes the two constraints "
     "comparable rather than sequential."),
    ("fig2", "fig2_binding_frontier", "Receiver load against objects per camera for six cameras at "
     "30~Hz on one core, log--log, for the three implementations. The dotted line is unity; the "
     "shaded band is the density the dataset contains ($n \\le 77$); the open marker is the 262-object "
     "threshold of the baseline. The curve is drawn only over the measured range."),
    ("fig3", "fig4_truncation", "Receiver utilisation (left axis) and $p99$ latency (right axis, log) "
     "for W4 as the per-camera cap $q$ is lowered. The vertical line is $q^\\ast = 174$, the cap at "
     "which $S(q^\\ast)$ equals the per-frame budget; values below it are the feasible side."),
    ("fig4", "fig5_real_density", "Workload measured on the nuScenes metadata. (a) Per-camera object "
     "count over the 204,894 camera frames, log counts. (b) The assumed-cost sweep, shown for "
     "reference only: it varies the per-object cost instead of using the measured curve and is not "
     "used as evidence anywhere in the paper."),
    ("fig5", "fig6_binding_frontier", "(a) Measured receiver service time $S(n)$ for the baseline "
     "implementation, log--log. (b) Cameras sustainable at 30~Hz as a function of the per-camera "
     "object count: below the line the configuration is schedulable, above it the budget binds."),
]

PREAMBLE = r"""\documentclass[10pt,journal]{IEEEtran}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{textcomp}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{longtable}
\usepackage{url}
\usepackage[hidelinks]{hyperref}
\graphicspath{{../../results/figures/}}
\providecommand{\tightlist}{\setlength{\itemsep}{0pt}\setlength{\parskip}{0pt}}
\renewcommand{\arraystretch}{1.05}
\begin{document}
\onecolumn
"""


def esc(t: str) -> str:
    for a, b in UNI:
        t = t.replace(a, b)
    return t


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    OUT.mkdir(parents=True, exist_ok=True)
    raw = SRC.read_text(encoding="utf-8")

    # 标题块 / 摘要 / 正文 / 声明
    i_abs = raw.index("# Abstract")
    i_intro = raw.index("# 1. Introduction")
    title_block = raw[:i_abs].strip()
    abstract_md = raw[i_abs:i_intro]
    body_md = raw[i_intro:]

    lines = [l.strip().replace("\ufeff", "") for l in title_block.split("\n") if l.strip()]
    # 标题块从 markdown 里取；文件头可能有 BOM，先去 BOM 再去 "#"
    title = lines[0].lstrip("#").strip()
    authors = lines[1].replace("\\*", "").replace("*", "").strip()
    affil = lines[2].strip()
    corr = lines[3].replace("\\*", "").replace("*", "").strip()

    abstract = abstract_md.split("\n", 1)[1].strip() if "\n" in abstract_md else ""
    idx_terms = ""
    if "Index Terms" in abstract:
        head, tail = abstract.split("Index Terms", 1)
        abstract = head.strip()
        idx_terms = tail.strip().lstrip("*").lstrip("-—–: ").strip()
    abstract = abstract.replace("%", r"\%")
    idx_terms = idx_terms.replace("%", r"\%")

    (OUT / "abstract.txt").write_text(abstract, encoding="utf-8")

    (OUT / "body.md").write_text(body_md, encoding="utf-8")

    subprocess.run(["pandoc", str(OUT / "body.md"), "-f", "markdown", "-t", "latex",
                    "--wrap=preserve", "-o", str(OUT / "body.tex")], check=True)

    # 只在 pandoc 产出的 .tex 上做 unicode → LaTeX 替换；
    # 若在 markdown 阶段替换，pandoc 会把 $...$ 当成需转义的字符。
    body_tex = esc((OUT / "body.tex").read_text(encoding="utf-8"))
    (OUT / "body.tex").write_text(body_tex, encoding="utf-8")

    figs = []
    for tag, fname, cap in FIGURES:
        pdf = FIGDIR / f"{fname}.pdf"
        assert pdf.exists(), pdf
        figs.append(
            "\\begin{figure*}[t]\n\\centering\n"
            f"\\includegraphics[width=0.95\\linewidth]{{../../results/figures/{fname}.pdf}}\n"
            f"\\caption{{{cap}}}\n\\label{{fig:{tag}}}\n\\end{{figure*}}\n"
        )
    (OUT / "figures.tex").write_text("\n".join(figs), encoding="utf-8")

    abs_tex = esc(abstract)
    main_tex = PREAMBLE + (
        f"\\title{{{esc(title)}}}\n"
        f"\\author{{{esc(authors)}\\\\ \\normalsize {esc(affil)}\\\\ "
        f"\\normalsize {esc(corr)}}}\n"
        "\\maketitle\n"
        "\\begin{abstract}\n" + abs_tex + "\n\\end{abstract}\n"
        "\\begin{IEEEkeywords}\n" + esc(idx_terms) + "\n\\end{IEEEkeywords}\n"
        "\\input{figures}\n"
        "\\input{body}\n"
        "\\end{document}\n"
    )
    (OUT / "main.tex").write_text(main_tex, encoding="utf-8")

    r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"],
                       cwd=OUT, capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        log = (OUT / "main.log").read_text(encoding="utf-8", errors="replace")
        err = [l for l in log.split("\n") if l.startswith("!") or "Error" in l][:8]
        print("BUILD FAILED")
        print("\n".join(err))
        print("\n".join(log.split("\n")[-25:]))
        sys.exit(1)

    for _ in range(2):
        subprocess.run(["pdflatex", "-interaction=nonstopmode", "main.tex"],
                       cwd=OUT, capture_output=True, text=True, errors="replace")

    log = (OUT / "main.log").read_text(encoding="utf-8", errors="replace")
    m = re.search(r"Output written on main\.pdf \((\d+) pages?, (\d+) bytes\)", log)
    print("PAGES:", m.group(1) if m else "unknown")
    warns = [l for l in log.split("\n") if "Overfull \\hbox" in l]
    print("overfull hboxes:", len(warns))
    print("pdf:", (OUT / "main.pdf").stat().st_size, "bytes")


if __name__ == "__main__":
    main()
