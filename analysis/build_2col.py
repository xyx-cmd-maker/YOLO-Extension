"""build_2col.py — two-column IEEEtran submission build.

The whole Markdown -> LaTeX conversion lives in ``build_latex.py``; this
driver only flips the geometry switch (no ``\\onecolumn``, tables column-wide,
``figure*`` for two-panel figures) and compiles to
``paper/latex/main2col.pdf``.

Run:  python analysis/build_2col.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_latex  # noqa: E402


def main() -> None:
    build_latex.build(two_col=True)


if __name__ == "__main__":
    main()
