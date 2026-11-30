"""build_conf.py — IEEEtran *conference* build of the six-page submission.

The Markdown -> LaTeX conversion, float placement and table geometry all live
in ``build_latex.py``; this driver only changes three things:

  * the source document   paper/CONFERENCE.md  (a self-sufficient condensation)
  * the class option      [10pt,conference] instead of [10pt,journal]
  * the figure subset     the three figures the condensation cites

Output: paper/latex/main_conf.pdf

Run:  python analysis/build_conf.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_latex  # noqa: E402

# only the figures the condensation actually cites; build_latex anchors every
# entry in this list, so an uncited figure would be pinned at the top of page 1.
CONF_TAGS = ("system", "1")
CONF_FIGURES = [f for f in build_latex.FIGURES if f[0] in CONF_TAGS]


def main() -> None:
    build_latex.build(
        two_col=True,
        source=build_latex.ROOT / "paper" / "CONFERENCE.md",
        classopt="conference",
        figures=CONF_FIGURES,
        stem_override="main_conf",
    )


if __name__ == "__main__":
    main()
