"""build_latex.py - paper/MANUSCRIPT.md -> IEEEtran LaTeX -> PDF (single-column proof build).

Usage:
    python analysis/build_latex.py        # writes paper/latex/main.pdf
    python analysis/build_2col.py         # imports build() with two_col=True

Layout contract (this file only; paper/MANUSCRIPT.md is read-only):

  * Tables become floating ``table`` / ``table*`` environments built with
    booktabs: one ``\\toprule``, one ``\\midrule`` under the header, one
    ``\\bottomrule``.  No vertical rules, no per-row ``\\hline``, no
    ``\\resizebox``.  Width is ``\\tabw`` = 3.5 in (the IEEEtran two-column
    column width) for normal tables and ``\\textwidth`` for the few tables
    that are genuinely page-wide; the choice is recorded in ``TABLE_CFG``.
  * Table font policy: ``\\small`` for tables with <= 5 columns,
    ``\\footnotesize`` for >= 6 columns.  No per-table font rescaling.
  * Table captions sit above the table body and figure captions below the
    figure (IEEE order); caption/body cannot separate because both live in
    the same float.
  * Figures are emitted at the first paragraph that cites them: single-panel
    figures as column-width ``figure[!htbp]``, two-panel figures as
    ``figure*[!tbp]`` at text width.
  * Section numbers are produced by LaTeX: the hand-written "3.1" style
    prefixes are stripped from the Markdown headings and in-text "\u00a73.1",
    "Table 4.2", "Fig. 5" references are rewired to ``\\ref`` so they keep
    pointing at the right object after renumbering.
  * ``\\FloatBarrier`` (placeins) at every top-level section boundary keeps
    floats within one page of their first reference.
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

# ---------------------------------------------------------------------------
# unicode -> LaTeX.  Applied to hand-generated table/caption material and,
# after pandoc, to the body text (pandoc leaves these characters alone).
# ---------------------------------------------------------------------------
UNI = [
    ("\u00b5", r"{\upshape\textmu{}}"),
    ("\u03bc", r"{\upshape\textmu{}}"),
    ("\u00d7", r"$\times$"),
    ("\u2265", r"$\ge$"),
    ("\u2264", r"$\le$"),
    ("\u2248", r"$\approx$"),
    ("\u00b1", r"$\pm$"),
    ("\u2192", r"$\to$"),
    ("\u2026", r"\ldots{}"),
    ("\u00a7", r"\S{}"),
    ("\u00a0", " "),
    ("\u2713", r"$\checkmark$"),
    ("\u2714", r"$\checkmark$"),
    ("\u25cb", r"$\circ$"),
    ("\u2717", r"$\times$"),
    ("\u25cf", r"$\bullet$"),
    ("\u2217", r"$*$"),
    ("\u2212", r"$-$"),
    ("\u2014", "---"),
    ("\u2013", "--"),
]


def uni(t: str) -> str:
    for a, b in UNI:
        t = t.replace(a, b)
    return t


def esc(t: str) -> str:
    """Unicode -> LaTeX for text that already is LaTeX (body.tex)."""
    return uni(t)


def _running_names(authors: str) -> str:
    """'Yuxuan Xia and Ziming Zeng' -> 'Y. Xia and Z. Zeng' for the running head."""
    pieces = [p.strip() for p in re.split(r",|\band\b", authors) if p.strip()]
    out = []
    for piece in pieces:
        words = piece.split()
        if len(words) >= 2:
            out.append(f"{words[0][0]}. {words[-1]}")
    return " and ".join(out) if out else authors


_SPECIALS = [
    ("\\", r"\textbackslash{}"),
    ("&", r"\&"),
    ("%", r"\%"),
    ("$", r"\$"),
    ("#", r"\#"),
    ("_", r"\_"),
    ("{", r"\{"),
    ("}", r"\}"),
]


def tex_escape(t: str) -> str:
    for a, b in _SPECIALS:
        t = t.replace(a, b)
    return t


_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITAL = re.compile(r"(?<!\*)\*([^*]+?)\*(?!\*)")
_CODE = re.compile(r"`([^`]+)`")
_MATH = re.compile(r"\$(.+?)\$")
_TOKEN = re.compile(r"\x01(\d+)\x01")
_TOKEN_N = [0]
_TOKENS: dict[str, str] = {}


def inline_tex(text: str, header: bool = False) -> str:
    """Markdown inline fragment -> LaTeX (math kept, code/bold/italic handled).

    ``header=True`` renders inline code as upright roman rather than
    ``\\texttt``: monospaced identifiers are ~30% wider and are the main cause
    of overfull table headers in a 3.5 in column.
    """

    def stash(latex: str) -> str:
        _TOKEN_N[0] += 1
        key = f"\x01{_TOKEN_N[0]}\x01"
        _TOKENS[key] = latex
        return key

    s = text
    s = _MATH.sub(lambda m: stash("$" + m.group(1) + "$"), s)

    def _code(m: re.Match[str]) -> str:
        body = tex_escape(m.group(1))
        return stash(body if header else r"\texttt{" + body + "}")

    s = _CODE.sub(_code, s)
    s = _BOLD.sub(lambda m: stash(r"\textbf{" + inline_tex(m.group(1), header) + "}"), s)
    s = _ITAL.sub(lambda m: stash(r"\emph{" + inline_tex(m.group(1), header) + "}"), s)
    s = tex_escape(s)
    s = uni(s)
    s = _TOKEN.sub(lambda m: _TOKENS[m.group(0)], s)
    return s


# ---------------------------------------------------------------------------
# Figures: (manuscript tag, file stem, wide fallback, caption)
#   wide=False -> column-width figure[!htbp] at \figw
#   wide=True  -> two-panel figure*[!tbp] at \textwidth
# The wide/column choice is made from the PDF MediaBox: >= 380 pt keeps text
# width, below that the figure is drawn at column size and goes in-column.
# ---------------------------------------------------------------------------
# Figures for the eight-page journal version (the TCE submission).  The
# eighteen-page proof and the six-page conference condensation keep their own
# list in FIGURES below so that neither is disturbed by a journal revision.
FIGURES_TCE = [
    (
        # referenced from the paragraph that ends Section III-A; first figure
        # in the document, so it prints as Fig. 1 and every other number +1.
        "system",
        "tce/fig1_system",
        True,
        "System model and the four-step audit.",
    ),
    (
        "2",
        "tce/fig2_platform",
        True,
        "Measurement platform: receiver variants, hosts, protocol and workloads.",
    ),
    (
        "3",
        "tce/fig3_cost",
        True,
        "Measured service time and the inverted capacity boundary.",
    ),
    (
        "4",
        "tce/fig4_regime",
        True,
        "Regime boundary and host-transfer margin.",
    ),
]

# Figures for the eighteen-page proof and the conference condensation.  Kept
# intact: build_conf.py selects from this list by tag, and the six-page PDF in
# the sealed package is produced from it.
FIGURES = [
    (
        "system",
        "fig0_system_model",
        False,
        "System model. Each of the $N_{\\text{cam}}$ camera nodes runs a detector "
        "and emits one object-list message per frame; a message carries $n$ records, "
        "each a payload of $r$ bytes plus a 16-byte envelope. The gateway is two "
        "single-server stages in tandem, a link stage and a receiver stage, and the "
        "two load expressions of Section~III-A are charged to the stage each belongs "
        "to. Capacity is reached when either load reaches unity.",
    ),
    (
        "1",
        "fig1_link_util",
        False,
        "Link capacity and receiver capacity on the same axis. Curves: objects per "
        "camera at which the 100BASE-T1 link reaches unity, for three, six and twelve "
        "cameras at 30~Hz, as a function of the per-record payload $r$, with the "
        "16-byte envelope charged in addition. The caps are 1,302 objects per camera "
        "at six cameras and 651 at twelve for $r=32$~B payloads (48-byte records), "
        "falling to 300 and 150 at $r=192$~B payloads (208-byte records). "
        "Horizontal lines: the twelve-camera receiver thresholds of Table~4.2 for the "
        "baseline and for binary-greedy; open circles mark where the twelve-camera "
        "link curve crosses each.",
    ),
    (
        "2",
        "fig2_binding_frontier",
        False,
        "Receiver load against objects per camera for six cameras at "
        "30~Hz on one core, log--log, for the three reference receivers. The dashed "
        "line is unity; the shaded band is the per-camera density the dataset "
        "contains ($n \\le 77$); the open marker is the 262-object threshold of the "
        "baseline. The curve is drawn only over the measured range.",
    ),
    (
        "3",
        "fig4_truncation",
        False,
        "Receiver utilisation (a) and $p99$ latency (b, log) at twelve cameras "
        "and 30~Hz under the baseline JSON-greedy cost curve, as the per-camera cap "
        "$q$ is lowered. The two binary implementations are not simulated here. The "
        "vertical dotted line marks $q^{\\ast}=174$, the cap at which "
        "$S(q^{\\ast})$ equals the per-frame budget and the load crosses unity; "
        "panel (b) puts the same caps against the 33.3~ms frame period.",
    ),
    (
        "6",
        "fig6_regime_map",
        True,
        "Where the two regimes meet. (a) The camera-count--density plane; the "
        "vertical line marks six cameras. Each curve is a log--log fit through the "
        "inverted boundary of one implementation on the reference host, i.e. the "
        "largest per-camera object count that stays within one core at 30~Hz; above "
        "the 300-object measurement ceiling the fit is extrapolated and no verdict is "
        "read from it. The shaded band, from the first failure to the last pass, is "
        "where the verdict depends on the implementation, closed at that ceiling "
        "because the fastest implementation never fails below it. Markers place the "
        "workloads of Sections~4.1 and~4.4 and the synthetic envelope W2--W4; the "
        "dotted curve repeats the baseline on the application-class development kit. "
        "(b) The three measured curves re-read as a host margin: load is linear in "
        "the service time, so $R=1/\\rho$ is how much slower a host may be before the "
        "verdict at that density changes, and $R=1$ is the boundary itself.",
    ),
]


def pdf_width(path: Path) -> float:
    """Native page width of a figure PDF in pt (0 if unreadable)."""
    try:
        raw = path.read_bytes()
        m = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)", raw)
        if m:
            return float(m.group(1))
    except OSError:
        pass
    return 0.0


# column width is 252 pt; a figure drawn at >= 380 pt would lose more than a
# third of its type size if squeezed into one column, so it keeps text width.
WIDE_PT = 380.0


# The system-model figure is cited as "Fig. 1" in the paragraph that closes
# Section III-A, but its tag is "system": anchor it on the sentence, not on a
# number (the other "Fig. 1" references mean fig1_link_util).
FIG_ANCHOR = {"system": r"shows the two stages"}


def figure_tex(tag: str, fname: str, hint: bool, caption: str) -> str:
    w = pdf_width(FIGDIR / f"{fname}.pdf")
    wide = (w >= WIDE_PT) if w > 0 else hint
    if wide:
        env, place, width = "figure*", "[!tbp]", r"\textwidth"
    else:
        env, place, width = "figure", "[!htbp]", r"\figw"
    return "\n".join(
        [
            rf"\begin{{{env}}}{place}",
            r"\centering",
            rf"\includegraphics[width={width}]{{../../results/figures/{fname}.pdf}}",
            r"\caption{" + rewrite_refs(inline_tex(caption)) + "}",
            rf"\label{{fig:{tag}}}",
            rf"\end{{{env}}}",
        ]
    )


# ---------------------------------------------------------------------------
# Per-table layout.  Keyed by the hand-written caption number.  Anything not
# listed falls back to the generic rules (tabular*, alignment from the
# Markdown separator row, font by column count).
# ---------------------------------------------------------------------------
_X = r">{\raggedright\arraybackslash}X"

# one Markdown "atom": bold span, math span, code span, or a bare word, so a
# wrap never splits inside **bold** / $math$ / `code`
_ATOM = re.compile(r"\*\*.+?\*\*|\$[^$]+\$|`[^`]+`|\S+")


def stack_md(md: str, width: int, align: str = "l", header: bool = False) -> str:
    r"""Wrap a Markdown cell into a \shortstack of converted LaTeX lines."""
    atoms = _ATOM.findall(md)
    if not atoms:
        return inline_tex(md, header)
    lines: list[str] = []
    cur = ""
    for a in atoms:
        cand = (cur + " " + a).strip()
        if len(re.sub(r"\*\*|\$|`", "", cand)) <= width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = a
    if cur:
        lines.append(cur)
    if len(lines) <= 1:
        return inline_tex(md, header)
    body = r"\\".join(inline_tex(x, header) for x in lines)
    return r"\shortstack[" + align + "]{" + body + "}"


TABLE_CFG = {
    # --- eight-page journal version --------------------------------------
    # Seven-column comparison table: wide, with stacked headers.
    "2.1:7": dict(span="full", font="footnotesize", mode="tabular*",
                  spec="l l c c c c c", header_stack=16, tabcolsep="3pt"),
    # Eight measured knots, four numeric columns: column width.
    "4.1:5": dict(font="footnotesize", mode="tabular*", spec="r r r r r"),
    # Eight columns: two-row header with \cmidrule and stacked names.
    "4.2:8": dict(span="full", font="footnotesize", mode="tabular*",
                  spec="l r r r r r r r", tabcolsep="2.5pt",
                  header_tex=[
                      r"Workload & Cam. & $n$ & \multicolumn{3}{c}{Receiver load}"
                      r" & \multicolumn{2}{c}{Link load}",
                      r"\cmidrule(lr){4-6}\cmidrule(lr){7-8}",
                      r" & & & \shortstack{Binary\\grid}"
                      r" & \shortstack{Binary\\greedy}"
                      r" & \shortstack{JSON\\greedy} & 32 B & 192 B",
                  ]),
    # --- eighteen-page proof and six-page conference condensation --------
    "2.1:8": dict(span="full", font="footnotesize", mode="tabular*",
                  spec="l l c c c c c c", header_stack=18, tabcolsep="2.5pt"),
    "4.2:5": dict(span="full", mode="tabular*",
                  spec="l r l l l", tabcolsep="4pt"),
    "4.4:8": dict(font="footnotesize", mode="tabular*",
                  spec="l r r r r r r r", tabcolsep="2pt", delay_paras=1,
                  body_stack={0: 11, 2: 9},
                  header_tex=[
                      r"Workload & Cam. & $n$ & \multicolumn{3}{c}{Receiver load}"
                      r" & \multicolumn{2}{c}{Link load}",
                      r"\cmidrule(lr){4-6}\cmidrule(lr){7-8}",
                      r" & & & \shortstack{Binary\\grid}"
                      r" & \shortstack{Binary\\greedy}"
                      r" & \shortstack{JSON\\greedy} & 32 B & 192 B",
                  ]),
    "3.1": dict(font="small", mode="tabular*", spec="l r"),
    "3.2": dict(font="footnotesize", mode="tabularx",
                spec="l " + _X + " " + _X + " " + _X),
    "3.3": dict(font="footnotesize", mode="tabular*",
                spec="l r r r r r r r", tabcolsep="3pt"),
}

# Tables without a caption are matched by their first header cell.
HEADER_CFG = {
    "Variant": dict(font="footnotesize", mode="tabularx",
                    spec="l " + _X + " " + _X + " " + _X),
}


def find_tables(lines: list[str]) -> list[dict]:
    """Locate pipe tables plus their caption paragraph."""
    blocks: list[dict] = []
    i, n = 0, len(lines)
    while i < n:
        if lines[i].lstrip().startswith("|"):
            j = i
            while j < n and lines[j].lstrip().startswith("|"):
                j += 1
            rows = [split_row(x) for x in lines[i:j]]
            if len(rows) >= 3 and is_sep(rows[1]) and all(
                len(r) == len(rows[0]) for r in rows
            ):
                blocks.append({"start": i, "end": j, "rows": rows})
            i = j
        else:
            i += 1
    return blocks


def split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def is_sep(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c) for c in cells)


def alignment(cells: list[str]) -> list[str]:
    out = []
    for c in cells:
        left, right = c.startswith(":"), c.endswith(":")
        out.append("c" if left and right else "r" if right else "l")
    return out


def paragraph_bounds(lines: list[str], i: int) -> tuple[int, int]:
    a = i
    while a > 0 and lines[a - 1].strip():
        a -= 1
    b = i
    while b + 1 < len(lines) and lines[b + 1].strip():
        b += 1
    return a, b


_CAP_RE = re.compile(r"^\*\*Table\s+(\d+)\.(\d+)\s*[:\u2014\u2013-]\s*(.*)$")


def parse_caption(line: str) -> tuple[str, str] | None:
    m = _CAP_RE.match(line.strip())
    if not m:
        return None
    num = f"{m.group(1)}.{m.group(2)}"
    body = m.group(3)
    # drop the closing ** of the bold caption lead, keep any tail note
    body = body.replace("**", "", 1) if "**" in body else body
    return num, body.strip()


def table_tex(tab: dict) -> str:
    num = tab.get("num", "")
    # Keyed by "number:columns" first so a document that reuses a table number
    # with a different width (the conference condensation shares 4.2 with the
    # journal) gets its own geometry instead of the journal's.
    cfg = dict(TABLE_CFG.get(f"{num}:{len(tab['header'])}", TABLE_CFG.get(num, {})))
    if not cfg:
        cfg = dict(HEADER_CFG.get(tab["header"][0].strip(), {}))
    ncols = len(tab["header"])
    maxlen = max((len(c) for row in tab["body"] for c in row), default=0)
    # Font policy: 8 pt for wide (>= 6 columns) or text-heavy tables, 9 pt
    # otherwise.  No per-table rescaling; the size follows the content.
    font = cfg.get("font", "footnotesize" if (ncols >= 6 or maxlen > 35) else "small")
    span = cfg.get("span", "column")
    mode = cfg.get("mode", "tabular*")
    width = r"\textwidth" if span == "full" else r"\tabw"
    env = "table*" if span == "full" else "table"
    place = "[!tbp]"

    spec = cfg.get("spec")
    if spec is None:
        spec = " ".join(alignment(tab["align"]))

    captioned = bool(tab["caption"])
    if captioned:
        out = [rf"\begin{{{env}}}{place}", r"\centering"]
        out.append(r"\caption{" + tab["caption"] + "}")
        if num:
            out.append(r"\label{tab:" + num.replace(".", "-") + "}")
    else:
        # An uncaptioned table is typeset in place: pushing it through the
        # float queue would stack it against the neighbouring captioned table
        # and read as one table with two bodies.
        out = [r"\begin{center}"]
    out.append("\\" + font)
    if cfg.get("tabcolsep"):
        out.append(r"\setlength{\tabcolsep}{" + cfg["tabcolsep"] + "}")
    if mode == "tabularx":
        out.append(r"\begin{tabularx}{" + width + "}{" + spec + "}")
    else:
        out.append(r"\begin{tabular*}{" + width + r"}{@{\extracolsep{\fill}}" + spec + "@{}}")
    out.append(r"\toprule")

    stack = cfg.get("header_stack")
    if cfg.get("header_tex"):
        for line in cfg["header_tex"]:
            out.append(line + ("" if line.startswith(r"\cmidrule") else r" \\"))
    else:
        cells = []
        for c in tab["header"]:
            cell = stack_md(c, stack, "c", header=True) if stack else inline_tex(c, header=True)
            cells.append(cell)
        out.append(" & ".join(cells) + r" \\")
    out.append(r"\midrule")

    body_stack = cfg.get("body_stack", {})
    for row in tab["body"]:
        cells = [
            stack_md(c, body_stack[i]) if i in body_stack else inline_tex(c)
            for i, c in enumerate(row)
        ]
        out.append(" & ".join(cells) + r" \\")
    out.append(r"\bottomrule")
    out.append(r"\end{tabularx}" if mode == "tabularx" else r"\end{tabular*}")
    out.append(rf"\end{{{env}}}" if captioned else r"\end{center}")
    return "\n".join(out)



# ---------------------------------------------------------------------------
# Reference rewrite: hand-written numbers -> \ref
# ---------------------------------------------------------------------------
_SECTION_2 = re.compile(r"\u00a7\s*(\d+)\.(\d+)")
_SECTION_1 = re.compile(r"\u00a7\s*(\d+)(?![\d.])")
_SECTIONS = re.compile(r"Sections\s+(\d+)\s+and\s+(\d+)")
# "Section 4.2" written out in words was leaked verbatim into the PDF until
# Round-7: only the "§" form was rewritten. Same for a plural pair of tables
# ("Tables 4.3 and 4.4"), where the singular rule consumed the first number and
# left "and 4.4" behind.
_SECTION_WORD = re.compile(r"Section\s+(\d+)\.(\d+)")
_TABLES2 = re.compile(r"Tables\s+(\d+)\.(\d+)\s+and\s+(\d+)\.(\d+)")
_TABLE = re.compile(r"Tables?\s*~?\s*(\d+)\.(\d+)")
_FIGURE = re.compile(r"\bFigure\s*~?\s*(\d+)\b")
_FIG = re.compile(r"\bFig\.\s*~?\s*(\d+)\b")


def rewrite_refs(s: str) -> str:
    # "Fig. 1 shows the two stages" is the system-model figure (tag "system");
    # every other "Fig. 1" is fig1_link_util.
    s = re.sub(r"Fig\.\s*1(\s+shows the two stages)",
               r"Fig.~\\ref{fig:system}\1", s, count=1)
    s = _SECTIONS.sub(lambda m: rf"Sections~\ref{{sec:{m.group(1)}}}~and~\ref{{sec:{m.group(2)}}}", s)
    s = _SECTION_2.sub(lambda m: rf"Section~\ref{{sec:{m.group(1)}-{m.group(2)}}}", s)
    s = _SECTION_1.sub(lambda m: rf"Section~\ref{{sec:{m.group(1)}}}", s)
    s = _SECTION_WORD.sub(lambda m: rf"Section~\ref{{sec:{m.group(1)}-{m.group(2)}}}", s)
    s = _TABLES2.sub(
        lambda m: rf"Tables~\ref{{tab:{m.group(1)}-{m.group(2)}}}~and~\ref{{tab:{m.group(3)}-{m.group(4)}}}", s)
    s = _TABLE.sub(lambda m: rf"Table~\ref{{tab:{m.group(1)}-{m.group(2)}}}", s)
    s = _FIGURE.sub(lambda m: rf"Figure~\ref{{fig:{m.group(1)}}}", s)
    s = _FIG.sub(lambda m: rf"Fig.~\ref{{fig:{m.group(1)}}}", s)
    return s


# ---------------------------------------------------------------------------
def read_source(path: Path | None = None) -> tuple[str, str, str, str, str, str, str]:
    src = SRC if path is None else Path(path)
    raw = src.read_text(encoding="utf-8").replace("\ufeff", "")
    lines = raw.split("\n")

    i_abs = next(i for i, l in enumerate(lines) if re.match(r"^#\s+Abstract\b", l, re.I))
    i_intro = next(
        (i for i, l in enumerate(lines) if re.match(r"^#\s+\d+\.\s+Introduction\b", l)),
        None,
    )
    if i_intro is None:
        i_intro = next(i for i, l in enumerate(lines) if re.match(r"^#\s+Introduction\b", l))

    title_block = [l.strip() for l in lines[:i_abs] if l.strip()]
    title = title_block[0].lstrip("#").strip()
    authors = title_block[1].replace("\\*", "").replace("*", "").strip()
    affil = title_block[2].strip()
    corr = title_block[3].replace("\\*", "").replace("*", "").strip()

    abstract = "\n".join(lines[i_abs + 1 : i_intro]).strip()
    idx_terms = ""
    if "Index Terms" in abstract:
        head, tail = abstract.split("Index Terms", 1)
        abstract = head.strip().rstrip("*").strip()
        idx_terms = tail.strip().lstrip("*:").lstrip("-\u2014\u2013: ").strip()
    abstract = abstract.replace("%", r"\%")
    idx_terms = idx_terms.replace("%", r"\%")

    body = "\n".join(lines[i_intro:])
    return title, authors, affil, corr, abstract, idx_terms, body


NUM_HEAD = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$")
HEAD = re.compile(r"^(#{1,3})\s+(.*?)\s*$")


def prepare_body(body: str, figures: list | None = None) -> tuple[str, list[dict], list[dict]]:
    """Return (markdown with placeholders, tables, headings)."""
    lines = body.split("\n")

    # -- headings -----------------------------------------------------------
    headings: list[dict] = []
    new_lines = list(lines)
    for i, line in enumerate(lines):
        m = HEAD.match(line)
        if not m:
            continue
        level = len(m.group(1))
        text = m.group(2).strip()
        num, title = None, text
        nm = NUM_HEAD.match(text)
        if nm:
            num, title = nm.group(1), nm.group(2).strip()
        low = title.lower()
        if low.startswith("references"):
            label, unnumbered = "sec:refs", True
        elif low.startswith("declarations"):
            label, unnumbered = "sec:decl", True
        elif num:
            label, unnumbered = "sec:" + num.replace(".", "-"), False
        else:
            label, unnumbered = "sec:" + re.sub(r"\W+", "-", low).strip("-")[:40], True
        headings.append(
            {"level": level, "num": num, "title": title,
             "label": label, "unnumbered": unnumbered, "line": i}
        )
        attr = " {#" + label + (" .unnumbered" if unnumbered else "") + "}"
        new_lines[i] = "#" * level + " " + title + attr
    lines = new_lines

    # -- tables -------------------------------------------------------------
    tables = find_tables(lines)
    deleted: set[int] = set()
    for t in tables:
        # caption paragraph directly above (single-line, separated by blanks)
        cap_idx = None
        k = t["start"] - 1
        while k >= 0 and not lines[k].strip():
            k -= 1
        if k >= 0:
            parsed = parse_caption(lines[k])
            if parsed:
                cap_idx = k
                t["num"], t["cap_md"] = parsed
        t["caption"] = rewrite_refs(inline_tex(t["cap_md"])) if cap_idx is not None else ""
        t.setdefault("num", "")
        t["header"] = t["rows"][0]
        t["align"] = t["rows"][1]
        t["body"] = t["rows"][2:]
        for j in range(t["start"], t["end"]):
            deleted.add(j)
        if cap_idx is not None:
            deleted.add(cap_idx)

    # -- first reference / placement ---------------------------------------
    insert: dict[int, list[str]] = {}

    def add_float(line_no: int, token: str) -> None:
        insert.setdefault(line_no, []).append(token)

    def first_ref(pattern: str, skip: str | None = None) -> int | None:
        for i, line in enumerate(lines):
            if i in deleted or not line.strip():
                continue
            if skip and re.search(skip, line):
                continue
            if re.search(pattern, line):
                return i
        return None

    for ti, t in enumerate(tables):
        token = f"ZZTABLE{ti}ZZ"
        base = t["start"]
        if "cap_md" in t:
            # place where the caption was
            base = t["start"] - 1
            while base > 0 and not lines[base].strip():
                base -= 1
        if t.get("num"):
            ref = first_ref(rf"Table\s+{re.escape(t['num'])}\b")
            if ref is not None:
                _, pend = paragraph_bounds(lines, ref)
                if pend + 1 > base:
                    base = pend + 1
            if TABLE_CFG.get(t["num"], {}).get("delay_paras", 0):
                # push the float past the following paragraph so page-wide
                # floats do not stack three-deep on one page
                j = t["end"]
                while j < len(lines) and (not lines[j].strip() or j in deleted):
                    j += 1
                if j < len(lines):
                    _, pend2 = paragraph_bounds(lines, j)
                    base = max(base, pend2 + 1)
        add_float(base, token)

    fig_delay: dict[str, int] = {"3": 2, "4": 4}
    for tag, fname, wide, caption in (FIGURES_TCE if figures is None else figures):
        if tag in FIG_ANCHOR:
            ref = first_ref(FIG_ANCHOR[tag])
        else:
            # "Fig. 1" in the Section III-A sentence belongs to the system
            # figure; do not let it anchor fig1_link_util there.
            ref = first_ref(rf"\b(?:Figs?\.?|Figures?)\s*{tag}(?![\d.])",
                            skip=FIG_ANCHOR["system"])
        if ref is None:
            ref = 0
        _, pend = paragraph_bounds(lines, ref)
        for _ in range(fig_delay.get(tag, 0)):
            j = pend + 1
            while j < len(lines) and (not lines[j].strip() or j in deleted):
                j += 1
            if j >= len(lines):
                break
            _, pend = paragraph_bounds(lines, j)
        add_float(pend + 1, "ZZFIG" + tag + "ZZ")

    # -- section barriers ---------------------------------------------------
    for h in headings:
        if h["level"] == 1 and h["num"] and not deleted.__contains__(h["line"]):
            add_float(h["line"], "ZZBARRIERZZ")

    # -- rebuild ------------------------------------------------------------
    out: list[str] = []
    for i, line in enumerate(lines):
        if i in insert:
            for token in insert[i]:
                if out and out[-1].strip():
                    out.append("")
                out.append(token)
                out.append("")
        if i in deleted:
            continue
        out.append(line)
    for token in insert.get(len(lines), []):
        out.extend(["", token, ""])
    md = "\n".join(out)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md, tables, headings


PREAMBLE = r"""\documentclass[lettersize,journal]{IEEEtran}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{textcomp}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{tabularx}
\usepackage{stfloats}
\usepackage{caption}
\usepackage{placeins}
\usepackage{xurl}
\usepackage[hidelinks]{hyperref}
% --- caption spacing (IEEE: table caption above, figure caption below) -----
\captionsetup[table]{skip=4pt,font=footnotesize,labelfont={footnotesize,sc},%
  textfont={footnotesize,sc},labelsep=newline,justification=centering,%
  singlelinecheck=false}
\captionsetup[figure]{skip=6pt,font=footnotesize,labelfont=footnotesize,%
  labelsep=period,justification=raggedright,singlelinecheck=false}
% --- breathing room around floats -----------------------------------------
\setlength{\textfloatsep}{12pt plus 2pt minus 2pt}
\setlength{\floatsep}{10pt plus 2pt minus 2pt}
\setlength{\intextsep}{10pt plus 2pt minus 2pt}
\setlength{\dbltextfloatsep}{12pt plus 2pt minus 2pt}
\setlength{\dblfloatsep}{10pt plus 2pt minus 2pt}
% IEEEtran allows four page-wide floats per page; two keeps figures from
% filling an entire page with nothing but floats.
\setcounter{dbltopnumber}{1}
% --- table geometry -------------------------------------------------------
\newlength{\tabw}
\newlength{\figw}
\renewcommand{\arraystretch}{1.05}
\graphicspath{{../../results/figures/}}
\providecommand{\tightlist}{\setlength{\itemsep}{0pt}\setlength{\parskip}{0pt}}
"""


def postprocess(tex: str, tables: list[dict], figures: list | None = None) -> str:
    # hand-written numbers -> \ref must run while "§" is still a character;
    # esc() turns it into \S{} and would hide every section reference.
    tex = rewrite_refs(tex)
    # unicode leftovers (pandoc converts most of these itself)
    tex = esc(tex)
    # pandoc escapes reference brackets as {[}n{]}
    tex = tex.replace(r"{[}", "[").replace(r"{]}", "]")

    # floats
    for ti, t in enumerate(tables):
        tex = tex.replace(f"ZZTABLE{ti}ZZ", table_tex(t))
    for tag, fname, wide, caption in (FIGURES_TCE if figures is None else figures):
        tex = tex.replace("ZZFIG" + tag + "ZZ", figure_tex(tag, fname, wide, caption))
    # A \FloatBarrier at every level-1 heading flush-empties a column whenever a
    # float is pending, which measurably wastes space (two pages were 43–57 %
    # empty). LaTeX's own [!tb] placement keeps floats within about a page of
    # their anchor, so the barrier is not needed for IEEE layout.
    tex = tex.replace("ZZBARRIERZZ", "")

    # References: hanging indent, 8 pt (IEEE reference format)
    mark = r"\section*{References}"
    pos = tex.find(mark)
    if pos >= 0:
        head, tail = tex[:pos], tex[pos:]
        tail = tail.replace(r"\addcontentsline{toc}{section}{References}", "")
        parts = tail.split("\n\n")
        fresh = [parts[0]]
        rest = []
        for p in parts[1:]:
            p = p.strip()
            if re.match(r"^\[\d+\]", p):
                p = r"\noindent\hangindent=1.6em\hangafter=1 " + p
            if p:
                rest.append(p)
        tail = "\n\n".join(fresh + [r"{\footnotesize", "\n\n".join(rest), "}"])
        tex = head + tail

    tex = tex.replace(r"\addcontentsline{toc}{section}{Declarations}", "")
    return tex


def compile_pdf(stem: str, tex_source: str) -> dict:
    (OUT / f"{stem}.tex").write_text(tex_source, encoding="utf-8")
    first = subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", f"{stem}.tex"],
        cwd=OUT, capture_output=True, text=True, errors="replace",
    )
    if first.returncode != 0:
        log = (OUT / f"{stem}.log").read_text(encoding="utf-8", errors="replace")
        errs = [l for l in log.split("\n") if l.startswith("!") or "Error" in l][:10]
        print("BUILD FAILED:", stem)
        print("\n".join(errs))
        print("\n".join(log.split("\n")[-30:]))
        raise SystemExit(1)
    for _ in range(2):
        subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", f"{stem}.tex"],
            cwd=OUT, capture_output=True, text=True, errors="replace",
        )

    log = (OUT / f"{stem}.log").read_text(encoding="utf-8", errors="replace")
    m = re.search(rf"Output written on {re.escape(stem)}\.pdf \((\d+) pages?, (\d+) bytes\)", log)
    lines = log.split("\n")
    return {
        "pages": int(m.group(1)) if m else -1,
        "bytes": int(m.group(2)) if m else 0,
        "overfull_hbox": sum("Overfull \\hbox" in l for l in lines),
        "overfull_vbox": sum("Overfull \\vbox" in l for l in lines),
        "underfull": sum("Underfull \\hbox" in l for l in lines),
        "errors": sum(l.startswith("!") for l in lines),
        "undefined": sum(
            ("undefined" in l.lower() and ("reference" in l.lower() or "citation" in l.lower()))
            for l in lines
        ),
        "rerun": sum("Rerun to get" in l for l in lines),
        "pdf": OUT / f"{stem}.pdf",
    }


def build(two_col: bool = False, source: Path | None = None,
          classopt: str | None = None, figures: list | None = None,
          stem_override: str | None = None) -> dict:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    OUT.mkdir(parents=True, exist_ok=True)

    title, authors, affil, corr, abstract, idx_terms, body = read_source(source)
    (OUT / "abstract.txt").write_text(abstract, encoding="utf-8")
    md, tables, headings = prepare_body(body, figures=figures)
    (OUT / ("body2col.md" if two_col else "body.md")).write_text(md, encoding="utf-8")

    tmp = OUT / ("_pandoc_2col.tex" if two_col else "_pandoc.tex")
    subprocess.run(
        ["pandoc", str(OUT / ("body2col.md" if two_col else "body.md")),
         "-f", "markdown", "-t", "latex", "--wrap=preserve", "-o", str(tmp)],
        check=True,
    )
    body_tex = postprocess(tmp.read_text(encoding="utf-8"), tables, figures)
    if two_col:
        # IEEE journal style opens the Introduction with a drop cap.  The
        # sentence is the only place this phrase occurs, so one replacement is
        # enough and the Markdown stays plain.
        body_tex = body_tex.replace(
            "Consumer vehicles increasingly carry",
            r"\IEEEPARstart{C}{onsumer} vehicles increasingly carry",
            1,
        )
    if classopt == "conference":
        # One reference size down (7 pt is IEEEtran's \scriptsize at 10 pt);
        # the wrapper token is emitted once for the whole reference block and
        # never anywhere else. 6.8 pt rather than 7 pt is what keeps the last
        # two of the eighteen references off a seventh page.
        body_tex = body_tex.replace("{\\footnotesize", "{\\fontsize{6.8}{8.2}\\selectfont", 1)
    tmp.unlink(missing_ok=True)
    body_name = "body2col.tex" if two_col else "body.tex"
    (OUT / body_name).write_text(body_tex, encoding="utf-8")

    if two_col:
        geometry = ("\\begin{document}\n"
                    "\\setlength{\\tabw}{\\columnwidth}\n"
                    "\\setlength{\\figw}{\\columnwidth}\n")
        stem = "main2col"
    else:
        geometry = ("\\begin{document}\n"
                    "\\onecolumn\n"
                    "\\setlength{\\tabw}{3.5in}\n"
                    "\\setlength{\\figw}{3.5in}\n")
        stem = "main"
    if stem_override:
        stem = stem_override

    preamble = PREAMBLE
    if classopt:
        preamble = preamble.replace("[lettersize,journal]", f"[10pt,{classopt}]", 1)
    if two_col:
        # An eight-page journal paper carries four page-wide floats; one per
        # page leaves columns short while the queue waits for a slot.  Two per
        # page packs them without turning a page into a float page.
        preamble = preamble.replace(
            "\\setcounter{dbltopnumber}{1}",
            "\\setcounter{dbltopnumber}{2}\n"
            "\\renewcommand{\\dbltopfraction}{0.9}\n"
            "\\renewcommand{\\topfraction}{0.9}\n"
            # Four page-wide floats over eight pages: the class default of
            # 12 pt above and below each one is a column-inch the text needs.
            "\\setlength{\\textfloatsep}{8pt plus 2pt minus 2pt}\n"
            "\\setlength{\\dbltextfloatsep}{8pt plus 2pt minus 2pt}\n"
            "\\setlength{\\dblfloatsep}{8pt plus 2pt minus 2pt}\n"
            "\\setcounter{topnumber}{4}\n"
            "\\setcounter{totalnumber}{6}\n"
            "\\renewcommand{\\textfraction}{0.07}\n"
            "\\renewcommand{\\floatpagefraction}{0.85}\n",
            1,
        )
    if classopt == "conference":
        # A six-page limit is spent on content, not on float gutters; IEEEtran's
        # defaults are tuned for a journal column and waste ~40 pt over five
        # floats. The reference block also drops one size. Floats are set at
        # 0.97 column width: a 3% shrink is invisible at print size and pays
        # for the two references that would otherwise spill onto a seventh page.
        preamble += (
            "\\setlength{\\textfloatsep}{8pt plus 1pt minus 1pt}\n"
            "\\setlength{\\floatsep}{7pt plus 1pt minus 1pt}\n"
            "\\setlength{\\intextsep}{7pt plus 1pt minus 1pt}\n"
            "\\setlength{\\dbltextfloatsep}{8pt plus 1pt minus 1pt}\n"
            "\\setlength{\\dblfloatsep}{7pt plus 1pt minus 1pt}\n"
            # Let the floats actually pack. With the class defaults a
            # full-width table can be deferred to a later page and leave a
            # column gap larger than the text that would have fitted in it,
            # which is what turns a six-page paper into a seven-page one.
            "\\setcounter{topnumber}{4}\n"
            "\\setcounter{dbltopnumber}{4}\n"
            "\\setcounter{totalnumber}{6}\n"
            "\\renewcommand{\\topfraction}{1.0}\n"
            "\\renewcommand{\\dbltopfraction}{1.0}\n"
            "\\renewcommand{\\textfraction}{0.05}\n"
            "\\renewcommand{\\floatpagefraction}{0.85}\n"
        )

    # IEEEtran conference papers want the \IEEEauthorblockN / \IEEEauthorblockA
    # form; a bare \\-separated block is set in a fixed-width box and overfulls.
    if esc(authors).lstrip().startswith(r"\IEEEauthorblockN"):
        author_tex = "\\author{" + esc(authors) + esc(affil) + esc(corr) + "}"
        m = re.search(r"\\IEEEauthorblockN\{([^{}]*)\}", esc(authors))
        meta_author = m.group(1) if m else ""
    else:
        # IEEE Transactions style: names on the byline, affiliation and the
        # corresponding e-mail in a \thanks footnote, exactly as
        # bare_jrnl_new_sample4.tex does it.  The previous form stacked three
        # \\-separated lines under the names, which no IEEE journal prints.
        author_tex = (
            f"\\author{{{esc(authors)}%\n"
            f"\\thanks{{{esc(authors)} are with the {esc(affil)}. {esc(corr)}.}}}}"
        )
        meta_author = esc(authors)

    # Running heads.  bare_jrnl_new_sample4.tex sets both marks; a submission
    # that omits them prints with no header at all and reads as a preprint.
    short_title = title if len(title) <= 60 else title[:60].rsplit(" ", 1)[0]
    running_right = f"{_running_names(esc(authors))}: {esc(short_title)}"
    mark_both = (
        "\\markboth{IEEE Transactions on Consumer Electronics}"
        "{" + running_right + "}\n"
    )

    main_tex = (
        preamble
        + geometry
        + f"\\title{{{esc(title)}}}\n"
        + author_tex + "\n"
        + mark_both
        + "\\maketitle\n"
        # Metadata for the submission PDF: IEEE's own checks and most
        # submission portals read the Info dictionary, and pdfTeX leaves it
        # empty unless hyperref is told otherwise.
        + "\\hypersetup{pdftitle={" + esc(title) + "},pdfauthor={" + esc(meta_author)
        + "},pdfsubject={Object-list gateway capacity for multi-camera automotive perception}"
        + ",pdfkeywords={" + esc(idx_terms) + "}}\n"
        + "\\begin{abstract}\n" + abstract + "\n\\end{abstract}\n"
        + "\\begin{IEEEkeywords}\n" + idx_terms + "\n\\end{IEEEkeywords}\n"
        + f"\\input{{{body_name.replace('.tex', '')}}}\n"
        + "\\end{document}\n"
    )
    stat = compile_pdf(stem, main_tex)
    print(f"[{stem}] pages={stat['pages']} bytes={stat['bytes']} "
          f"overfull_hbox={stat['overfull_hbox']} overfull_vbox={stat['overfull_vbox']} "
          f"underfull={stat['underfull']} tex_errors={stat['errors']} "
          f"undefined={stat['undefined']} rerun={stat['rerun']}")
    return stat


def main() -> None:
    build(two_col=False)


if __name__ == "__main__":
    main()

