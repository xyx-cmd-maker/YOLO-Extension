"""build_2col.py — 双栏 IEEEtran 投稿版构建。

与 build_latex.py 的区别：
  * 不用 \\onecolumn，走 IEEEtran 默认双栏；
  * pandoc 的 longtable 在双栏下非法，这里改写成
    \\resizebox{\\columnwidth}{!}{tabular}，非浮动、不排 float 队列、不会 overfull；
  * 图保持 figure* 跨栏，宽度 \\textwidth。

产物：paper/latex/main2col.tex / main2col.pdf
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "paper" / "latex"

UNI = [("µ", r"\textmu{}"), ("×", r"$\times$"), ("≥", r"$\ge$"), ("≤", r"$\le$"),
       ("≈", r"$\approx$"), ("±", r"$\pm$"), ("→", r"$\to$"), ("…", r"\ldots{}"),
       ("§", r"\S{}"), ("\u00a0", " "), ("✓", r"$\checkmark$"), ("○", r"$\circ$"),
       ("✗", r"$\times$"), ("●", r"$\bullet$"), ("−", r"$-$")]

PREAMBLE = r"""\documentclass[10pt,journal]{IEEEtran}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{textcomp}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{xurl}
\usepackage[hidelinks]{hyperref}
\sloppy
\setlength{\textfloatsep}{8pt plus 2pt minus 2pt}
\setlength{\floatsep}{6pt plus 1pt minus 1pt}
\setlength{\intextsep}{6pt plus 1pt minus 1pt}
\graphicspath{{../../results/figures/}}
\providecommand{\tightlist}{\setlength{\itemsep}{0pt}\setlength{\parskip}{0pt}}
\renewcommand{\arraystretch}{1.05}
\begin{document}
"""


def convert_tables(t: str) -> str:
    # pandoc 把每个单元包进 0.10\columnwidth 的 minipage，窄列里文字必然溢出。
    # 整个 tabular 随后会被 \resizebox 缩放到列宽，所以让列取自然宽度即可。
    # 必须同时处理 [b] 与 [t] 两种对齐，否则会留下未闭合的 \begin。
    n_before = t.count(r"\begin{minipage}")
    t = re.sub(r"\\begin\{minipage\}\[[bt]\]\{[^}]*\}(?:\\raggedright)?\s*", "", t)
    n_after = t.count(r"\begin{minipage}")
    if n_before and n_after:
        raise SystemExit(f"minipage strip incomplete: {n_after} left of {n_before}")
    t = t.replace(r"\end{minipage}", "").replace(r"\strut", "")

    # longtable -> 非浮动 resizebox 包住的 tabular
    t = re.sub(r"\\begin\{longtable\}\[\]\{@\{\}([^{}]*?)@\{\}\}",
               lambda m: r"\noindent\resizebox{\columnwidth}{!}{%" + "\n"
                         r"\begin{tabular}{@{}" + m.group(1) + r"@{}}", t)
    t = t.replace(r"\end{longtable}", "\\end{tabular}}")
    for cmd in ("\\endfirsthead", "\\endhead", "\\endfoot", "\\endlastfoot"):
        t = t.replace(cmd, "")
    return t


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    body = (OUT / "body.tex").read_text(encoding="utf-8")
    # IEEEtran 自动编号会与稿件自带的手工编号叠加（"I. 1. INTRODUCTION"），
    # 手工编号必须保留（正文用 §4.3 交叉引用），所以标题不参与自动编号。
    body = body.replace("\\section{", "\\section*{").replace("\\subsection{", "\\subsection*{")
    body = convert_tables(body)
    for a, b in UNI:
        body = body.replace(a, b)
    (OUT / "body2col.tex").write_text(body, encoding="utf-8")

    figs = (OUT / "figures.tex").read_text(encoding="utf-8").replace(
        "width=0.95\\linewidth", "width=\\textwidth")
    (OUT / "figures2col.tex").write_text(figs, encoding="utf-8")

    main_tex = (OUT / "main.tex").read_text(encoding="utf-8")
    extra = ("\\usepackage{xurl}\n\\sloppy\n"
             "\\setlength{\\textfloatsep}{8pt plus 2pt minus 2pt}\n"
             "\\setlength{\\floatsep}{6pt plus 1pt minus 1pt}\n"
             "\\setlength{\\intextsep}{6pt plus 1pt minus 1pt}\n")
    main_tex = main_tex.replace("\\begin{document}", extra + "\\begin{document}")
    main_tex = main_tex.replace("\\onecolumn\n", "")
    main_tex = main_tex.replace("\\input{figures}", "\\input{figures2col}")
    main_tex = main_tex.replace("\\input{body}", "\\input{body2col}")
    (OUT / "main2col.tex").write_text(main_tex, encoding="utf-8")

    r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "main2col.tex"],
                       cwd=OUT, capture_output=True, text=True, errors="replace")
    log = (OUT / "main2col.log").read_text(encoding="utf-8", errors="replace")
    if r.returncode != 0:
        errs = [l for l in log.split("\n") if l.startswith("!")]
        print("FAILED:", errs[:5])
        return

    for _ in range(2):
        subprocess.run(["pdflatex", "-interaction=nonstopmode", "main2col.tex"],
                       cwd=OUT, capture_output=True, text=True, errors="replace")
    log = (OUT / "main2col.log").read_text(encoding="utf-8", errors="replace")
    m = re.search(r"Output written on main2col\.pdf \((\d+) pages?, (\d+) bytes\)", log)
    print("PAGES:", m.group(1) if m else "?")
    print("overfull:", len([l for l in log.split("\n") if "Overfull \\hbox" in l]))
    print("underfull:", len([l for l in log.split("\n") if "Underfull \\hbox" in l]))
    print("pdf bytes:", (OUT / "main2col.pdf").stat().st_size)


if __name__ == "__main__":
    main()
