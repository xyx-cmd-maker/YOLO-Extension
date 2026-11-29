#!/usr/bin/env python3
"""check_manifest.py — machine-check the traceability table in docs/RESULT-MANIFEST.md.

What it does
------------
1. File/key resolution.  Every backticked token in the manifest that names a
   repository artefact (``results/...``, ``paper/...``, ``analysis/...``,
   ``docs/...``) is resolved against the file system.  A file token opens the
   row's data context; the key tokens that follow it in the same table row are
   resolved inside that file.  A token may also carry its key path inline
   (``results/foo.json::a.b.0``).

2. Semantic figure mapping, both builds.  The manifest's ``PDF figure | File |
   LaTeX label | Single-column proof page | Two-column submission page | Caption
   anchor`` table is checked against ``paper/latex/body.tex`` and
   ``body2col.tex`` (which file each label includes), ``main.aux`` /
   ``main2col.aux`` (which number and page each label compiled to) and the
   actual PDF pages extracted with ``pdftotext`` (literal ``Fig. N.`` plus the
   first five tokens of the caption anchor).  Freshness is checked for both
   builds (aux newer than its body source, PDF newer than its aux).  If any
   source, aux, PDF or ``pdftotext`` is unavailable, the check prints
   ``SEMANTIC CHECK SKIPPED (reason)`` and fails; it never pretends to pass,
   and a layout that cannot be read is a failure, never a silent skip.

3. Derived rows.  Any table row with a cell exactly ``derived`` must be in a
   table with ``formula``, ``inputs`` and ``value`` columns, all three cells
   non-empty.  Its ``stored field`` must resolve to an object in
   ``results/derived_fields.json`` that itself carries formula/inputs/value; the
   manifest value must equal the stored ``manifest_value``.  Every derived field
   in the JSON must be referenced by a manifest row, and every input field path
   must resolve.

4. No ``[NO FIELD`` markers may remain.

Key-path grammar
----------------
Segments are separated by ``.``.  A segment may be

* an exact dict key                     ``variants.json_greedy.joint_mean``
* ``*`` over dict keys or list indices   ``variants.*.joint_mean``, ``rows.*.cap``
* a partial glob over dict keys         ``agg.bin_greedy|*.median_us``
* a list index                          ``rows.0.cap``, ``rows[-1].cap``
* a key with trailing list indices      ``rows[0].cap``, ``counts[0][2]``

``.json`` files are resolved completely.  Other artefacts (``.npz``, ``.pdf``,
``.txt``, ``.py``, ...) are checked for existence only; a key token attached to
one of them is reported as ``SKIP`` (binary / non-JSON), never as a pass and
never as a failure.

Exit status
-----------
0 — every file exists, every JSON key path resolves, every figure mapping is
    semantically verified, and every derived row is complete.
1 — at least one path, key, semantic mapping or derived-row check fails; a
    compact summary table is printed.
2 — the manifest itself is missing.

Standard library only: json, re, shutil, subprocess, sys, pathlib.  The
semantic figure check needs the external ``pdftotext`` binary (Poppler).

Usage
-----
    python analysis/check_manifest.py [--verbose]
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "docs" / "RESULT-MANIFEST.md"
BODY_TEX = ROOT / "paper" / "latex" / "body.tex"
BODY2COL_TEX = ROOT / "paper" / "latex" / "body2col.tex"
MAIN_AUX = ROOT / "paper" / "latex" / "main.aux"
MAIN2COL_AUX = ROOT / "paper" / "latex" / "main2col.aux"
MAIN_PDF = ROOT / "paper" / "latex" / "main.pdf"
MAIN2COL_PDF = ROOT / "paper" / "latex" / "main2col.pdf"
DERIVED_JSON = ROOT / "results" / "derived_fields.json"

PREFIXES = ("results/", "paper/", "analysis/", "docs/")
FILE_SUFFIXES = (".json", ".npz", ".npy", ".txt", ".md", ".py", ".pdf", ".tex", ".log", ".csv")
BACKTICK = re.compile(r"`([^`]*)`")
KEY_TOKEN = re.compile(r"^[A-Za-z0-9_*][A-Za-z0-9_.*|\-\[\]]*$")
INDEX_PART = re.compile(r"^(.*?)((?:\[[^\]]*\])*)$")
BRACKETS = re.compile(r"\[([^\]]*)\]")


class ResolveError(Exception):
    """A key path does not resolve inside one JSON document."""


def preview_keys(obj: dict, limit: int = 8) -> str:
    keys = list(obj.keys())
    shown = ", ".join(repr(k) for k in keys[:limit])
    if len(keys) > limit:
        shown += f", … ({len(keys)} keys)"
    return shown or "<empty dict>"


def fmt_value(value: object, limit: int = 72) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        text = repr(value)
    text = text.replace("\n", " ")
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def glob_match(pattern: str, key: str) -> bool:
    if "*" not in pattern:
        return pattern == key
    return re.fullmatch(re.escape(pattern).replace(r"\*", ".*"), key) is not None


def apply_indices(label: str, value: object, indices: list[str]) -> tuple[str, object]:
    for raw in indices:
        try:
            index = int(raw)
        except ValueError as exc:  # pragma: no cover - defensive
            raise ResolveError(f"bad list index [{raw}] at {label!r}") from exc
        if not isinstance(value, list):
            raise ResolveError(
                f"index [{raw}] applied to {type(value).__name__} at {label!r}"
            )
        try:
            value = value[index]
        except IndexError as exc:
            raise ResolveError(
                f"list index {index} out of range at {label!r} (length {len(value)})"
            ) from exc
        label = f"{label}[{index}]"
    return label, value


def resolve_key_path(document: object, key_path: str) -> list[tuple[str, object]]:
    """Return [(concrete_label, value), ...]; wildcards may yield several nodes."""
    nodes: list[tuple[str, object]] = [("", document)]
    for segment in key_path.split("."):
        if not segment:
            raise ResolveError(f"empty segment in key path {key_path!r}")
        match = INDEX_PART.match(segment)
        base, bracket_text = match.group(1), match.group(2)
        indices = BRACKETS.findall(bracket_text)
        produced: list[tuple[str, object]] = []
        for label, node in nodes:
            if isinstance(node, dict):
                if "*" in base:
                    hits = [(k, v) for k, v in node.items() if glob_match(base, k)]
                    if not hits:
                        raise ResolveError(
                            f"no key matches {base!r} under {label or '<root>'}; "
                            f"keys: {preview_keys(node)}"
                        )
                    produced.extend(
                        (f"{label}.{k}" if label else k, v) for k, v in hits
                    )
                elif base in node:
                    produced.append((f"{label}.{base}" if label else base, node[base]))
                else:
                    raise ResolveError(
                        f"missing key {base!r} under {label or '<root>'}; "
                        f"keys: {preview_keys(node)}"
                    )
            elif isinstance(node, list):
                if base == "*":
                    produced.extend(
                        (f"{label}.{i}", item) for i, item in enumerate(node)
                    )
                elif re.fullmatch(r"-?\d+", base):
                    try:
                        produced.append((f"{label}.{base}", node[int(base)]))
                    except IndexError as exc:
                        raise ResolveError(
                            f"list index {base} out of range under {label!r} "
                            f"(length {len(node)})"
                        ) from exc
                else:
                    raise ResolveError(
                        f"cannot use key {base!r} on a list under {label or '<root>'}; "
                        f"use an index or '*'"
                    )
            else:
                raise ResolveError(
                    f"cannot descend into {type(node).__name__} at {label or '<root>'}"
                )
        if not produced:
            raise ResolveError(f"key path {key_path!r} matched no node")
        checked: list[tuple[str, object]] = []
        for label, value in produced:
            checked.append(apply_indices(label, value, indices))
        nodes = checked
    return nodes


class CheckSection:
    """One named semantic check: collected lines + hard failures."""

    def __init__(self, title: str) -> None:
        self.title = title
        self.lines: list[str] = []
        self.failures: list[str] = []
        self.checked = 0
        self.extra: dict[str, int] = {}

    def info(self, message: str) -> None:
        self.lines.append(f"  {message}")

    def ok(self, message: str) -> None:
        self.lines.append(f"  OK   {message}")

    def fail(self, message: str) -> None:
        self.lines.append(f"  FAIL {message}")
        self.failures.append(message)

    def skipped(self, reason: str) -> None:
        message = f"SEMANTIC CHECK SKIPPED ({reason})"
        self.lines.append(f"  {message}")
        self.failures.append(message)


def strip_code(cell: str) -> str:
    return cell.replace("`", "").strip()


def normalize_header(cell: str) -> str:
    return re.sub(r"\s+", " ", strip_code(cell).lower()).strip()


def first_code(cell: str) -> str:
    match = re.search(r"`([^`]*)`", cell)
    return match.group(1).strip() if match else ""


def split_table_row(line: str) -> list[str] | None:
    text = line.strip()
    if not text.startswith("|"):
        return None
    text = text[1:]
    if text.endswith("|"):
        text = text[:-1]
    return [cell.strip() for cell in text.split("|")]


def parse_tables(lines: list[str]) -> list[dict]:
    tables: list[dict] = []
    index = 0
    while index < len(lines):
        if split_table_row(lines[index]) is None:
            index += 1
            continue
        start = index + 1
        raw_rows: list[tuple[int, list[str]]] = []
        while index < len(lines):
            cells = split_table_row(lines[index])
            if cells is None:
                break
            raw_rows.append((index + 1, cells))
            index += 1
        if len(raw_rows) < 2:
            continue
        header = [normalize_header(cell) for cell in raw_rows[0][1]]
        data: list[tuple[int, list[str]]] = []
        for line_no, cells in raw_rows[1:]:
            if cells and all(
                re.fullmatch(r":?-{2,}:?", cell.replace(" ", ""))
                for cell in cells
                if cell
            ):
                continue
            data.append((line_no, cells))
        tables.append({"header": header, "rows": data, "line": start})
    return tables


def column_index(header: list[str], *needles: str) -> int:
    for index, name in enumerate(header):
        if all(needle in name for needle in needles):
            return index
    return -1


def cell_at(cells: list[str], index: int) -> str:
    if 0 <= index < len(cells):
        return cells[index].strip()
    return ""


def tex_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def contains_token_run(haystack: list[str], needle: list[str]) -> bool:
    if not needle or len(needle) > len(haystack):
        return False
    width = len(needle)
    return any(
        haystack[start : start + width] == needle
        for start in range(len(haystack) - width + 1)
    )


def parse_body_figures(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    figures: list[dict] = []
    for match in re.finditer(
        r"\\begin\{(figure\*?)\}(.*?)\\end\{\1\}", text, flags=re.S
    ):
        block = match.group(2)
        include = re.search(
            r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}", block
        )
        label = re.search(r"\\label\{(fig:[^}]*)\}", block)
        if not include or not label:
            continue
        raw = include.group(1).strip().replace("\\", "/")
        target = Path(raw)
        if not target.is_absolute():
            target = (path.parent / target).resolve()
        figures.append({"label": label.group(1), "path": target})
    return figures


def parse_aux_labels(path: Path) -> dict[str, tuple[int, int]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    labels: dict[str, tuple[int, int]] = {}
    pattern = r"\\newlabel\{(fig:[^}]*)\}\{\{([^{}]+)\}\{([^{}]+)\}"
    for match in re.finditer(pattern, text):
        try:
            labels[match.group(1)] = (int(match.group(2)), int(match.group(3)))
        except ValueError:
            continue
    return labels


def pdf_page_text(pdf: Path, page: int) -> str:
    proc = subprocess.run(
        [
            "pdftotext",
            "-layout",
            "-f",
            str(page),
            "-l",
            str(page),
            str(pdf),
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise ResolveError(
            f"pdftotext failed on page {page}: {proc.stderr.strip()}"
        )
    return proc.stdout


def find_page_columns(header: list[str]) -> tuple[int, int]:
    """Return (single-column page column, two-column page column) indices."""
    single = two = -1
    for index, name in enumerate(header):
        if "page" not in name:
            continue
        if "single" in name or "proof" in name:
            single = index
        if "two" in name or "2col" in name or "submission" in name:
            two = index
    return single, two


def check_figure_semantics(lines: list[str]) -> CheckSection:
    """Verify every manifest PDF figure row against both PDF builds.

    Chain checked per row, once for the single-column proof and once for the
    two-column submission build: manifest PDF number == LaTeX label number in
    the corresponding ``.aux``; manifest file == the ``\\includegraphics``
    target of that label in body.tex / body2col.tex; the manifest layout page
    == the page recorded in that ``.aux``; and the actual PDF page (extracted
    with ``pdftotext``) carries the literal ``Fig. N.`` plus the first five
    tokens of the caption anchor.  Both builds must be fresh (aux newer than
    its body source, PDF newer than its aux).  A missing source, aux, PDF or
    ``pdftotext`` is recorded as a failure, never as a silent pass.
    """
    section = CheckSection(
        "SEMANTIC FIGURE CHECK (PDF number -> file -> label -> page; "
        "main.pdf + main2col.pdf)"
    )
    tables = parse_tables(lines)
    figure_table = None
    for table in tables:
        header = table["header"]
        if column_index(header, "pdf figure") >= 0 and "file" in header:
            figure_table = table
            break
    if figure_table is None:
        section.fail(
            "no figure table with columns 'PDF figure' and 'File' found"
        )
        return section

    header = figure_table["header"]
    num_col = column_index(header, "pdf figure")
    file_col = column_index(header, "file")
    label_col = column_index(header, "label")
    single_col, two_col = find_page_columns(header)
    anchor_col = column_index(header, "caption")
    if min(num_col, file_col, label_col, anchor_col) < 0:
        section.fail(
            "figure table must have PDF figure, File, LaTeX label and "
            "Caption anchor columns"
        )
        return section
    if single_col < 0 or two_col < 0:
        section.fail(
            "figure table must carry both a 'single-column proof page' and a "
            "'two-column submission page' column; a single 'PDF page' column "
            "no longer identifies which build the page belongs to"
        )
        return section

    rows = []
    for line_no, cells in figure_table["rows"]:
        number_match = re.search(r"Fig\.\s*(\d+)", strip_code(cell_at(cells, num_col)))
        if not number_match:
            continue
        rows.append(
            {
                "line": line_no,
                "number": int(number_match.group(1)),
                "file": strip_code(cell_at(cells, file_col)),
                "label": strip_code(cell_at(cells, label_col)),
                "page_single": strip_code(cell_at(cells, single_col)),
                "page_two": strip_code(cell_at(cells, two_col)),
                "anchor": strip_code(cell_at(cells, anchor_col)),
            }
        )
    if not rows:
        section.fail("figure table has no parsable 'Fig. N' rows")
        return section

    required_sources = (
        (BODY_TEX, "source"),
        (BODY2COL_TEX, "source"),
        (MAIN_AUX, "aux"),
        (MAIN2COL_AUX, "aux"),
        (MAIN_PDF, "PDF"),
        (MAIN2COL_PDF, "PDF"),
    )
    missing_sources = [
        f"{kind} {path.relative_to(ROOT).as_posix()}"
        for path, kind in required_sources
        if not path.is_file()
    ]
    if missing_sources:
        section.skipped("required sources missing: " + "; ".join(missing_sources))
        return section
    if shutil.which("pdftotext") is None:
        section.skipped("pdftotext not found on PATH")
        return section

    freshness = (
        (MAIN_AUX, BODY_TEX, "main.aux", "body.tex"),
        (MAIN_PDF, MAIN_AUX, "main.pdf", "main.aux"),
        (MAIN2COL_AUX, BODY2COL_TEX, "main2col.aux", "body2col.tex"),
        (MAIN2COL_PDF, MAIN2COL_AUX, "main2col.pdf", "main2col.aux"),
    )
    for newer, older, newer_name, older_name in freshness:
        if newer.stat().st_mtime + 1 < older.stat().st_mtime:
            section.fail(
                f"{newer_name} is older than {older_name}; rebuild before "
                f"trusting the mapping"
            )

    body_figures = parse_body_figures(BODY_TEX)
    body_by_label = {item["label"]: item["path"] for item in body_figures}
    body2_figures = parse_body_figures(BODY2COL_TEX)
    body2_by_label = {item["label"]: item["path"] for item in body2_figures}
    aux = parse_aux_labels(MAIN_AUX)
    aux2 = parse_aux_labels(MAIN2COL_AUX)
    manifest_labels = {row["label"] for row in rows}

    for source_name, mapping in (
        ("body.tex", body_by_label),
        ("body2col.tex", body2_by_label),
    ):
        missing = sorted(manifest_labels - set(mapping))
        extra = sorted(set(mapping) - manifest_labels)
        if missing:
            section.fail(f"labels missing from {source_name}: {missing}")
        if extra:
            section.fail(f"main figures in {source_name} absent from manifest: {extra}")
    for aux_name, labels in (("main.aux", aux), ("main2col.aux", aux2)):
        missing = sorted(manifest_labels - set(labels))
        extra = sorted(set(labels) - manifest_labels)
        if missing:
            section.fail(f"labels missing from {aux_name}: {missing}")
        if extra:
            section.fail(f"figure labels in {aux_name} absent from manifest: {extra}")

    number_mismatches = [
        f"{label}: main={aux.get(label)} main2col={aux2.get(label)}"
        for label in sorted(manifest_labels)
        if aux.get(label) and aux2.get(label) and aux[label][0] != aux2[label][0]
    ]
    if number_mismatches:
        section.fail(f"main2col.aux number mismatch: {number_mismatches}")
    elif not (manifest_labels - set(aux2)):
        section.ok(
            f"main.aux vs main2col.aux figure numbers agree: "
            f"{len(manifest_labels)}/{len(manifest_labels)}"
        )

    page_cache: dict[int, str] = {}
    page_cache_2: dict[int, str] = {}
    for row in rows:
        number = row["number"]
        line_no = row["line"]
        label = row["label"]
        file_text = row["file"]
        target = ROOT / file_text
        prefix = f"Fig. {number} (L{line_no})"
        problems: list[str] = []

        if not file_text.startswith("results/") or not target.is_file():
            section.fail(f"{prefix}: file missing or outside results/: {file_text!r}")
            continue
        for source_name, mapping in (
            ("body.tex", body_by_label),
            ("body2col.tex", body2_by_label),
        ):
            if label not in mapping:
                problems.append(f"LaTeX label {label!r} not in {source_name}")
            elif mapping[label].resolve() != target.resolve():
                problems.append(
                    f"manifest file {file_text!r} != {source_name} "
                    f"includegraphics for {label} "
                    f"({mapping[label].relative_to(ROOT).as_posix()!r})"
                )
        if label not in aux:
            problems.append(f"label {label!r} not in main.aux")
        if label not in aux2:
            problems.append(f"label {label!r} not in main2col.aux")
        if problems:
            for message in problems:
                section.fail(f"{prefix}: {message}")
            continue

        aux_number, aux_page = aux[label]
        aux2_number, aux2_page = aux2[label]
        if aux_number != number:
            problems.append(f"main.aux says {label} is figure {aux_number}")
        if aux2_number != number:
            problems.append(f"main2col.aux says {label} is figure {aux2_number}")

        page_single = None
        page_two = None
        try:
            page_single = int(row["page_single"])
        except ValueError:
            problems.append(
                f"unparsable single-column page {row['page_single']!r}"
            )
        try:
            page_two = int(row["page_two"])
        except ValueError:
            problems.append(f"unparsable two-column page {row['page_two']!r}")
        if page_single is not None and page_single != aux_page:
            problems.append(
                f"single-column page {page_single} != main.aux page {aux_page}"
            )
        if page_two is not None and page_two != aux2_page:
            problems.append(
                f"two-column page {page_two} != main2col.aux page {aux2_page}"
            )
        if problems:
            for message in problems:
                section.fail(f"{prefix}: {message}")
            continue

        anchor = tex_tokens(row["anchor"])[:5]
        for layout, pdf, page, cache in (
            ("single-column main.pdf", MAIN_PDF, aux_page, page_cache),
            ("two-column main2col.pdf", MAIN2COL_PDF, aux2_page, page_cache_2),
        ):
            try:
                if page not in cache:
                    cache[page] = pdf_page_text(pdf, page)
                page_text = cache[page]
            except ResolveError as exc:
                problems.append(f"{layout}: {exc}")
                continue
            if not re.search(rf"Fig\.\s*{number}\.", page_text):
                problems.append(
                    f"{layout}: literal 'Fig. {number}.' not found on page {page}"
                )
                continue
            if not contains_token_run(tex_tokens(page_text), anchor):
                problems.append(
                    f"{layout}: caption anchor {row['anchor']!r} not found on "
                    f"page {page}"
                )
        if problems:
            for message in problems:
                section.fail(f"{prefix}: {message}")
            continue
        section.ok(
            f"{prefix} -> {file_text}  [{label}, main.pdf p{aux_page}, "
            f"main2col.pdf p{aux2_page}, aux #{aux_number}]"
        )

    section.checked = len(rows)
    section.extra["two-column page mappings checked"] = len(rows)

    return section


def resolve_repo_field(
    expression: str, cache: dict[str, object]
) -> tuple[Path, list[tuple[str, object]]]:
    """Resolve a repo-relative ``file.json::key.path`` field expression."""
    if "::" not in expression:
        raise ResolveError(f"not a 'file::key' expression: {expression!r}")
    file_text, key_path = expression.split("::", 1)
    path = ROOT / file_text
    if not path.is_file():
        raise ResolveError(f"input file does not exist: {file_text}")
    if path.suffix.lower() != ".json":
        return path, []
    if file_text not in cache:
        cache[file_text] = load_json(path)
    return path, resolve_key_path(cache[file_text], key_path)


def iter_derived_fields(document: object, prefix: str = "") -> list[tuple[str, dict]]:
    """Collect every dict in ``derived_fields.json`` that has formula/inputs/value."""
    found: list[tuple[str, dict]] = []
    if isinstance(document, dict):
        if all(key in document for key in ("formula", "inputs", "value")):
            found.append((prefix, document))
            return found
        for key, value in document.items():
            child = f"{prefix}.{key}" if prefix else key
            found.extend(iter_derived_fields(value, child))
    elif isinstance(document, list):
        for index, value in enumerate(document):
            child = f"{prefix}.{index}" if prefix else str(index)
            found.extend(iter_derived_fields(value, child))
    return found


def check_derived_rows(
    lines: list[str], json_cache: dict[str, object]
) -> CheckSection:
    """Every row marked ``derived`` needs formula + inputs + value, and must
    resolve to a stored derived field whose formula/inputs/value are present."""
    section = CheckSection("DERIVED FIELD CHECK (rows marked 'derived')")
    tables = parse_tables(lines)
    required = ("formula", "inputs", "value")
    rows: list[dict] = []

    for table in tables:
        header = table["header"]
        formula_col = column_index(header, "formula")
        inputs_col = column_index(header, "inputs")
        value_col = column_index(header, "value")
        field_col = column_index(header, "stored field")
        if field_col < 0:
            field_col = column_index(header, "field")
        for line_no, cells in table["rows"]:
            if not any(strip_code(cell).lower() == "derived" for cell in cells):
                continue
            rows.append(
                {
                    "line": line_no,
                    "cells": cells,
                    "header": header,
                    "formula_col": formula_col,
                    "inputs_col": inputs_col,
                    "value_col": value_col,
                    "field_col": field_col,
                }
            )

    if not rows:
        if any("derived quantities" in line.lower() for line in lines):
            section.fail("'Derived quantities' section exists but has no 'derived' rows")
        else:
            section.info("no rows marked 'derived' (nothing to check)")
        return section

    manifest_fields: list[str] = []
    for row in rows:
        line_no = row["line"]
        cells = row["cells"]
        problems: list[str] = []
        for name in required:
            column = column_index(row["header"], name)
            if column < 0:
                problems.append(f"missing '{name}' column")
        if problems:
            section.fail(f"L{line_no}: " + "; ".join(problems))
            continue
        formula = strip_code(cell_at(cells, row["formula_col"]))
        inputs = strip_code(cell_at(cells, row["inputs_col"]))
        value = strip_code(cell_at(cells, row["value_col"]))
        if not formula:
            problems.append("empty formula")
        if not inputs:
            problems.append("empty inputs")
        elif not re.search(r"`(?:results|paper|analysis|docs)/[^`]+`", cell_at(cells, row["inputs_col"])):
            problems.append("inputs has no backticked repo field path")
        if not value:
            problems.append("empty value")
        stored = first_code(cell_at(cells, row["field_col"]))
        if not stored:
            problems.append("empty stored-field path")
        if problems:
            section.fail(f"L{line_no}: " + "; ".join(problems))
            continue
        try:
            _, nodes = resolve_repo_field(stored, json_cache)
        except ResolveError as exc:
            section.fail(f"L{line_no}: stored field {stored!r} does not resolve: {exc}")
            continue
        if len(nodes) != 1 or not isinstance(nodes[0][1], dict):
            section.fail(f"L{line_no}: stored field {stored!r} is not one object")
            continue
        node = nodes[0][1]
        absent = [key for key in required if key not in node]
        if absent:
            section.fail(f"L{line_no}: stored field {stored!r} lacks {absent}")
            continue
        if not node["formula"] or not node["inputs"] or node["value"] is None:
            section.fail(f"L{line_no}: stored field {stored!r} has empty formula/inputs/value")
            continue
        manifest_value = node.get("manifest_value")
        if not isinstance(manifest_value, str) or not manifest_value.strip():
            section.fail(f"L{line_no}: stored field {stored!r} lacks manifest_value")
            continue
        if re.sub(r"\s+", " ", manifest_value.strip()) != re.sub(r"\s+", " ", value):
            section.fail(
                f"L{line_no}: value column does not equal stored manifest_value "
                f"({value!r} != {manifest_value!r})"
            )
            continue
        manifest_fields.append(stored)
        section.ok(f"L{line_no}: derived row -> {stored}")

    section.checked = len(rows)

    if not DERIVED_JSON.is_file():
        section.fail(f"derived JSON not found: {DERIVED_JSON.relative_to(ROOT)}")
        return section
    try:
        document = load_json(DERIVED_JSON)
    except ResolveError as exc:
        section.fail(str(exc))
        return section
    derived_fields = iter_derived_fields(document)
    stored_paths = {
        f"results/derived_fields.json::{path}" for path, _ in derived_fields
    }
    input_stamps = document.get("inputs_files", {})
    if isinstance(input_stamps, dict):
        newest_input = None
        for stamp in input_stamps.values():
            if not isinstance(stamp, dict) or "path" not in stamp:
                continue
            path = ROOT / str(stamp["path"])
            if path.is_file() and (
                newest_input is None or path.stat().st_mtime > newest_input[1]
            ):
                newest_input = (path, path.stat().st_mtime)
        if newest_input and DERIVED_JSON.stat().st_mtime + 1 < newest_input[1]:
            section.fail(
                "results/derived_fields.json is older than "
                f"{newest_input[0].relative_to(ROOT).as_posix()}; rerun analysis/derive_fields.py"
            )
    manifest_set = set(manifest_fields)
    missing = sorted(stored_paths - manifest_set)
    extra = sorted(manifest_set - stored_paths)
    if missing:
        section.fail(f"derived JSON fields not referenced by a manifest derived row: {missing}")
    if extra:
        section.fail(f"manifest derived rows point outside derived_fields.json: {extra}")

    input_total = input_ok = 0
    for path, node in derived_fields:
        if not isinstance(node.get("inputs"), list) or not node["inputs"]:
            section.fail(f"{path}: inputs must be a non-empty list")
            continue
        for expression in node["inputs"]:
            input_total += 1
            try:
                resolve_repo_field(str(expression), json_cache)
                input_ok += 1
            except ResolveError as exc:
                section.fail(f"{path}: input {expression!r} does not resolve: {exc}")
    section.info(
        f"derived rows: {len(rows)}    stored fields: {len(manifest_fields)}/{len(rows)}"
    )
    section.info(
        f"JSON derived quantities: {len(derived_fields)}    "
        f"input field paths: {input_ok}/{input_total} resolved    "
        f"unreferenced: {len(missing)}    missing: {len(extra)}"
    )
    return section


def split_inline_key(span: str) -> tuple[str, str]:
    """Split 'results/foo.json::a.b' / 'results/foo.json#a.b' into file + key."""
    for separator in ("::", "#"):
        if separator not in span:
            continue
        head, tail = span.split(separator, 1)
        if head.lower().endswith(FILE_SUFFIXES):
            return head, tail
    return span, ""


def as_file_token(span: str) -> str | None:
    text = span.strip()
    if " " in text or "\t" in text:
        return None
    if text.startswith(PREFIXES) and text.lower().endswith(FILE_SUFFIXES):
        return text
    return None


def as_key_token(span: str) -> str | None:
    text = span.strip()
    if not text or " " in text or "\t" in text:
        return None
    if text.startswith("."):  # leading-dot suffix: ambiguous, must be reported
        return text
    if KEY_TOKEN.fullmatch(text):
        return text
    return None


class Report:
    def __init__(self, line_no: int, line_text: str) -> None:
        self.line_no = line_no
        self.line_text = line_text.strip()
        self.items: list[dict] = []

    def add(self, kind: str, name: str, status: str, detail: str = "") -> None:
        self.items.append(
            {"kind": kind, "name": name, "status": status, "detail": detail}
        )

    @property
    def has_failure(self) -> bool:
        return any(item["status"] == "FAIL" for item in self.items)

    @property
    def files(self) -> list[str]:
        return [item["name"] for item in self.items if item["kind"] == "file"]

    @property
    def status(self) -> str:
        if self.has_failure:
            return "FAIL"
        if any(item["status"] == "SKIP" for item in self.items):
            return "OK*"
        return "OK"


def load_json(path: Path) -> object:
    try:
        with path.open(encoding="utf-8-sig") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ResolveError(f"cannot parse JSON: {exc}") from exc


def print_check_section(section: CheckSection) -> None:
    print()
    print(section.title)
    for line in section.lines:
        print(line)


def check_manifest(verbose: bool) -> int:
    print(f"RESULT-MANIFEST checker — {MANIFEST.relative_to(ROOT).as_posix()}")
    print(f"verbose: {'on' if verbose else 'off'}")
    print()

    lines = MANIFEST.read_text(encoding="utf-8").splitlines()
    json_cache: dict[str, object] = {}
    reports: list[Report] = []
    ignored_tokens: list[tuple[int, str]] = []
    file_total = file_ok = key_total = key_ok = key_skipped = 0

    for line_no, line in enumerate(lines, start=1):
        spans = BACKTICK.findall(line)
        if not spans:
            continue
        report = Report(line_no, line)
        current_file: Path | None = None
        current_kind = ""

        for span in spans:
            file_name, inline_key = split_inline_key(span)
            file_token = as_file_token(span)
            if file_token is not None:
                path_text = file_token
                inline_key = ""
            elif inline_key and as_file_token(file_name) is not None:
                path_text = file_name
            else:
                path_text = None

            if path_text is not None:
                relative = Path(path_text)
                target = ROOT / relative
                exists = target.is_file()
                file_total += 1
                if exists:
                    file_ok += 1
                    report.add("file", path_text, "OK")
                else:
                    report.add("file", path_text, "FAIL", "file does not exist")
                current_file = target
                current_kind = target.suffix.lower()
                if not exists:
                    current_file = None
                # Inline symbol (analysis/figures.py::fig1_link_util): verify def.
                if exists and inline_key and current_kind == ".py":
                    source = target.read_text(encoding="utf-8", errors="replace")
                    if re.search(rf"^def\s+{re.escape(inline_key)}\b", source, re.M):
                        report.add("symbol", f"{path_text}::{inline_key}", "OK")
                    else:
                        report.add(
                            "symbol", f"{path_text}::{inline_key}", "FAIL",
                            "no top-level def with that name",
                        )
                    continue
                # Inline key path (results/foo.json::a.b) resolves immediately.
                if exists and inline_key and current_kind == ".json":
                    key_total += 1
                    try:
                        if path_text not in json_cache:
                            json_cache[path_text] = load_json(target)
                        nodes = resolve_key_path(json_cache[path_text], inline_key)
                        key_ok += 1
                        report.add(
                            "key", f"{path_text}::{inline_key}", "OK",
                            summarize_nodes(nodes, 110 if verbose else 72),
                        )
                    except ResolveError as exc:
                        report.add("key", f"{path_text}::{inline_key}", "FAIL", str(exc))
                continue

            key_text = as_key_token(span)
            if key_text is None:
                if span.strip():
                    ignored_tokens.append((line_no, span.strip()))
                continue
            if current_file is None:
                ignored_tokens.append((line_no, span.strip()))
                continue
            if current_kind != ".json":
                key_total += 1
                key_skipped += 1
                report.add(
                    "key",
                    key_text,
                    "SKIP",
                    f"{current_kind or 'binary'} artefact: existence checked, key not machine-verifiable",
                )
                continue
            key_total += 1
            cache_key = str(current_file.relative_to(ROOT).as_posix())
            try:
                if cache_key not in json_cache:
                    json_cache[cache_key] = load_json(current_file)
                nodes = resolve_key_path(json_cache[cache_key], key_text)
                key_ok += 1
                report.add(
                    "key", key_text, "OK",
                    summarize_nodes(nodes, 110 if verbose else 72),
                )
            except ResolveError as exc:
                report.add("key", key_text, "FAIL", str(exc))

        if report.items:
            reports.append(report)
            if verbose:
                print(f"L{report.line_no:>3}  {report.line_text}")
            for item in report.items:
                marker = {"OK": "OK  ", "FAIL": "FAIL", "SKIP": "SKIP"}[item["status"]]
                detail = f"  {item['detail']}" if item["detail"] else ""
                print(
                    f"  L{report.line_no:<3} {item['kind'].upper():<6} "
                    f"{marker:<4} {item['name']:<46}{detail}".rstrip()
                )
        if verbose:
            print()

    failures = [item for report in reports for item in report.items if item["status"] == "FAIL"]

    # ---- P0-04 semantic checks (not mere path existence) -------------------
    semantic_failures: list[str] = []

    no_field_hits = [
        (line_no, line.strip())
        for line_no, line in enumerate(lines, start=1)
        if "[NO FIELD" in line
    ]
    print()
    print("NO-FIELD CHECK")
    if no_field_hits:
        for line_no, text in no_field_hits:
            print(f"  FAIL L{line_no}: {text[:110]}")
            semantic_failures.append(f"L{line_no}: [NO FIELD] marker remains")
    else:
        print("  OK   no '[NO FIELD' markers remain")

    figure_check = check_figure_semantics(lines)
    derived_check = check_derived_rows(lines, json_cache)
    for section in (figure_check, derived_check):
        print_check_section(section)
        semantic_failures.extend(section.failures)

    print()
    print("SEMANTIC SUMMARY")
    print(f"  semantic figure mappings checked : {figure_check.checked}")
    for label, value in figure_check.extra.items():
        print(f"  {label:<32} : {value}")
    print(f"  derived rows checked             : {derived_check.checked}")

    if failures:
        print()
        print("FAILURES")
        for report in reports:
            for item in report.items:
                if item["status"] == "FAIL":
                    print(f"  L{report.line_no}: {item['kind']} {item['name']!r} — {item['detail']}")
    if verbose and ignored_tokens:
        print()
        print("IGNORED backticked tokens (prose, figure/function names, or unbound):")
        for line_no, token in ignored_tokens:
            print(f"  L{line_no}: {token!r}")

    print()
    print("=" * 78)
    print(f"{'line':>4}  {'file(s)':<44} {'keys':>4}  status")
    print("-" * 78)
    for report in reports:
        files = report.files
        file_text = (files[0] if files else "—")
        if len(files) > 1:
            file_text += f" +{len(files) - 1}"
        key_count = sum(1 for item in report.items if item["kind"] == "key")
        print(f"{report.line_no:>4}  {file_text:<44} {key_count:>4}  {report.status}")
    print("-" * 78)
    print(
        f"lines with paths : {len(reports)}    "
        f"files: {file_ok}/{file_total} ok    "
        f"keys: {key_ok}/{key_total} ok"
        + (f", {key_skipped} skipped (non-JSON)" if key_skipped else "")
        + f"    failures: {len(failures)}"
        + f"    semantic failures: {len(semantic_failures)}"
    )
    if semantic_failures:
        print()
        print("SEMANTIC FAILURES")
        for message in semantic_failures:
            print(f"  - {message}")
    if failures or semantic_failures:
        print("result: FAIL")
        return 1
    print("result: PASS" + (" (with non-JSON keys skipped)" if key_skipped else ""))
    return 0


def summarize_nodes(nodes: list[tuple[str, object]], limit: int) -> str:
    if len(nodes) == 1:
        return fmt_value(nodes[0][1], limit)
    parts = [f"{label}={fmt_value(value, 32)}" for label, value in nodes]
    text = ", ".join(parts)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def main(argv: list[str]) -> int:
    unknown = [arg for arg in argv if arg != "--verbose"]
    if unknown:
        print(f"usage: python analysis/check_manifest.py [--verbose]", file=sys.stderr)
        print(f"unknown argument(s): {' '.join(unknown)}", file=sys.stderr)
        return 2
    if not MANIFEST.is_file():
        print(f"manifest not found: {MANIFEST}", file=sys.stderr)
        return 2
    return check_manifest(verbose="--verbose" in argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
