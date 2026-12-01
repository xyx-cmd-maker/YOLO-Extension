#!/usr/bin/env python3
"""derive_fields.py -- materialise every derived number in the result manifest.

The manifest (``docs/RESULT-MANIFEST.md``) used to contain rows such as
``[NO FIELD -- formula]`` for quantities that were computed in prose or in a
one-off script.  That is not traceable: a reader cannot tell which input
fields produced the number, and a future edit can silently change it.

This script recomputes the derived quantities from the result JSONs and writes
them to ``results/derived_fields.json``.  Every quantity is stored as an object
with at least

    formula          the symbolic expression used
    inputs           repo-relative JSON field paths (``file.json::a.b``)
    value            the computed value (nested dict/list/number)

and, where the number is quoted in the paper, ``paper_reported`` plus an
alignment check against ``paper/MANUSCRIPT.md``.

The link rate is read from ``results/wire_bytes.json`` field ``link``.  That
field is the 100BASE-T1 *effective payload* rate of 11.25 MB/s, i.e. it already
contains the 0.90 line-rate factor.  The factor is NOT applied a second time.

Run:
    C:\\Python314\\python.exe analysis/derive_fields.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUT = RESULTS / "derived_fields.json"
MANUSCRIPT = ROOT / "paper" / "MANUSCRIPT.md"

FRAME_RATE_HZ = 30.0
CAMERAS = (3, 6, 12)
RECORD_BYTES = (32, 192)
TOL = 0.1  # paper rounding tolerance for Table 4.2 / crossover values


class DeriveError(Exception):
    """A source value is missing or inconsistent with the paper."""


def load_json(name: str) -> object:
    path = RESULTS / name
    try:
        with path.open(encoding="utf-8-sig") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise DeriveError(f"cannot read {path}: {exc}") from exc


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_stamp(name: str) -> dict:
    path = RESULTS / name
    return {
        "path": f"results/{name}",
        "bytes": path.stat().st_size,
        "mtime": datetime.fromtimestamp(path.stat().st_mtime)
        .astimezone()
        .isoformat(timespec="seconds"),
        "sha256": sha256_of(path),
    }


def manuscript_text() -> str:
    try:
        return MANUSCRIPT.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise DeriveError(f"cannot read {MANUSCRIPT}: {exc}") from exc


def _bold_number(cell: str) -> float | None:
    match = re.search(r"\*\*([0-9]+(?:\.[0-9]+)?)\*\*", cell)
    return float(match.group(1)) if match else None


def _percent(cell: str) -> float | None:
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%", cell)
    return float(match.group(1)) if match else None


def parse_manuscript_table_4_2(text: str) -> dict[int, dict[str, float | None]]:
    """Read the 5/6/8/12-camera rows of paper Table 4.2."""
    lines = text.splitlines()
    start = next(
        (index for index, line in enumerate(lines) if line.startswith("**Table 4.2:")),
        None,
    )
    if start is None:
        raise DeriveError("paper/MANUSCRIPT.md: '**Table 4.2:' heading not found")
    rows: dict[int, dict[str, float | None]] = {}
    for line in lines[start : start + 25]:
        match = re.match(r"\|\s*(5|6|8|12)\s*\|", line)
        if not match:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            raise DeriveError(f"paper Table 4.2 row has {len(cells)} cells: {line!r}")
        rows[int(match.group(1))] = {
            "json_greedy": _bold_number(cells[2]),
            "bin_greedy": _bold_number(cells[3]),
        }
    if set(rows) != {5, 6, 8, 12}:
        raise DeriveError(f"paper Table 4.2: parsed camera rows {sorted(rows)}")
    return rows


def parse_manuscript_table_4_4_link(text: str) -> dict[str, dict[str, float]]:
    """Read the two link columns of the three observed joint rows."""
    lines = text.splitlines()
    start = next(
        (index for index, line in enumerate(lines) if line.startswith("**Table 4.4:")),
        None,
    )
    if start is None:
        raise DeriveError("paper/MANUSCRIPT.md: '**Table 4.4:' heading not found")
    rows: dict[str, dict[str, float]] = {}
    labels = {"Observed mean": "R-mean", "Observed p99": "R-p99", "Observed max": "R-max"}
    for line in lines[start : start + 25]:
        match = re.match(r"\|\s*(Observed mean|Observed p99|Observed max)\s*\(joint\)\s*\|", line)
        if not match:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 7:
            raise DeriveError(f"paper Table 4.4 row has {len(cells)} cells: {line!r}")
        values = {"32": _percent(cells[6]), "192": _percent(cells[7])}
        if values["32"] is None or values["192"] is None:
            raise DeriveError(f"paper Table 4.4 link cells unparsable: {line!r}")
        rows[labels[match.group(1)]] = values  # type: ignore[assignment]
    if set(rows) != {"R-mean", "R-p99", "R-max"}:
        raise DeriveError(f"paper Table 4.4: parsed rows {sorted(rows)}")
    return rows


def parse_manuscript_crossover(text: str) -> dict[str, float]:
    match = re.search(
        r"places (?:it|the crossover) at ([0-9]+(?:\.[0-9]+)?)\s*B for the baseline and "
        r"([0-9]+(?:\.[0-9]+)?)\s*B for\s+binary-greedy",
        text,
        flags=re.S,
    )
    if not match:
        raise DeriveError("paper/MANUSCRIPT.md: crossover sentence not found")
    return {"json_greedy": float(match.group(1)), "bin_greedy": float(match.group(2))}


def parse_link_rate(wire_bytes: dict) -> tuple[float, str]:
    raw = wire_bytes["link"]
    if not isinstance(raw, str):
        raise DeriveError("wire_bytes.json::link is not a string")
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*MB/s", raw)
    if not match:
        raise DeriveError(f"cannot parse MB/s from wire_bytes.json::link = {raw!r}")
    rate = float(match.group(1)) * 1_000_000.0
    if abs(rate - 11_250_000.0) > 1.0:
        raise DeriveError(f"unexpected link rate {rate}; expected 11.25 MB/s")
    return rate, raw


def invert_piecewise(ns: list[float], us: list[float], target: float) -> float:
    """Invert a strictly increasing piecewise-linear curve at ``target``."""
    if len(ns) != len(us) or len(ns) < 2:
        raise DeriveError("service curve arrays have inconsistent lengths")
    for left, right in zip(us, us[1:]):
        if right <= left:
            raise DeriveError("service curve is not strictly increasing")
    if target < us[0]:
        raise DeriveError(f"target {target} below measured curve minimum {us[0]}")
    if target > us[-1]:
        raise DeriveError(f"target {target} above measured curve maximum {us[-1]}")
    for i in range(len(ns) - 1):
        if us[i] <= target <= us[i + 1]:
            fraction = (target - us[i]) / (us[i + 1] - us[i])
            return ns[i] + fraction * (ns[i + 1] - ns[i])
    raise DeriveError(f"no bracket found for target {target}")


def check_paper(name: str, computed: float, reported: float, tol: float = TOL) -> dict:
    diff = abs(computed - reported)
    return {
        "paper": reported,
        "computed": computed,
        "abs_diff": diff,
        "tolerance": tol,
        "passes": diff <= tol,
    }


def require(condition: bool, message: str) -> None:
    if not condition:
        raise DeriveError(message)


def paper_number(value: float | None, label: str) -> float:
    if value is None:
        raise DeriveError(f"paper number is not parsable: {label}")
    return float(value)


def build() -> dict:
    wire = load_json("wire_bytes.json")
    capacity = load_json("capacity_map.json")
    service = load_json("service_model.json")
    joint = load_json("joint_per_variant.json")
    nuscenes = load_json("nuscenes_joint.json")
    micro = load_json("microbench_v2.json")

    manuscript = manuscript_text()
    paper_42 = parse_manuscript_table_4_2(manuscript)
    paper_44 = parse_manuscript_table_4_4_link(manuscript)
    paper_crossover = parse_manuscript_crossover(manuscript)

    rate, rate_raw = parse_link_rate(wire)
    envelope = float(wire["envelope_bytes"])
    require(envelope == 16.0, f"envelope_bytes = {envelope}, expected 16")
    require(float(wire["binary_record_bytes"]) == 38.0, "binary_record_bytes != 38")

    outputs: dict[str, object] = {}
    alignment: dict[str, object] = {}

    # ---- 1. link capacity: R / (N f (r + h)) --------------------------------
    link_caps: dict[str, dict[str, float]] = {}
    for cameras in CAMERAS:
        link_caps[str(cameras)] = {}
        for record in RECORD_BYTES:
            link_caps[str(cameras)][str(record)] = rate / (
                cameras * FRAME_RATE_HZ * (record + envelope)
            )
    outputs["link_caps"] = {
        "objects_per_camera": {
            "formula": "R_link / (N_cam * f * (r + h))",
            "inputs": [
                "results/wire_bytes.json::link",
                "results/wire_bytes.json::envelope_bytes",
            ],
            "assumptions": {
                "frame_rate_hz": FRAME_RATE_HZ,
                "cameras": list(CAMERAS),
                "record_bytes": list(RECORD_BYTES),
                "h_envelope_bytes": envelope,
            },
            "value": link_caps,
            "paper_reported": {
                "6": {"32": 1302, "192": 300},
                "12": {"32": 651, "192": 150},
            },
            "manifest_value": (
                "6 cam: 1,302 (32 B) / 300 (192 B); "
                "12 cam: 651 (32 B) / 150 (192 B); "
                "3 cam: 2,604 (32 B) / 601 (192 B)"
            ),
            "note": (
                "R_link is wire_bytes.json::link = 11.25 MB/s, which already "
                "contains the 0.90 effective-payload factor; 0.90 is not applied again."
            ),
        }
    }

    # ---- 2. baseline receiver thresholds by camera count ---------------------
    camera_workloads = {
        5: "W2 5x100 @30Hz",
        6: "R-p99  6x30 @30Hz",
        8: "W3 8x200 @30Hz",
        12: "W4 12x300 @30Hz",
    }
    by_cameras: dict[str, float] = {}
    inputs: list[str] = []
    invariance: dict[str, object] = {"checked_record_bytes": [32, 96, 192]}
    for cameras, workload in camera_workloads.items():
        receiver = capacity["workloads"][workload]["receiver"]
        values = [receiver[str(record)]["saturation_n"] for record in (32, 96, 192)]
        require(
            None not in values and max(values) - min(values) < 1e-9,
            f"saturation_n for {workload} is not record-length invariant: {values}",
        )
        by_cameras[str(cameras)] = values[0]
        inputs.append(
            f"results/capacity_map.json::workloads.{workload}.receiver.32.saturation_n"
        )
    invariance["all_equal"] = True
    outputs["receiver_thresholds"] = {
        "by_cameras": {
            "formula": (
                "saturation_n = S_baseline^{-1}(1 / (N_cam * f)); "
                "receiver cost is per object, so the value does not depend on record length"
            ),
            "inputs": inputs,
            "assumptions": {
                "variant": "json_greedy (baseline)",
                "frame_rate_hz": FRAME_RATE_HZ,
            },
            "value": by_cameras,
            "paper_alignment": {
                str(cameras): check_paper(
                    str(cameras),
                    by_cameras[str(cameras)],
                    paper_number(
                        paper_42[cameras]["json_greedy"],
                        f"Table 4.2 json_greedy at {cameras} cameras",
                    ),
                )
                for cameras in (5, 6, 8, 12)
            },
            "record_length_invariance": invariance,
            "manifest_value": (
                "5 cam {:.1f}; 6 cam {:.1f}; 8 cam {:.1f}; 12 cam {:.1f} "
                "(baseline json_greedy, independent of record length)"
            ).format(*(paper_42[c]["json_greedy"] for c in (5, 6, 8, 12))),
            "note": (
                "Raw fields are capacity_map.json workloads.*.receiver.{32,96,192}"
                ".saturation_n; the three record lengths carry identical values."
            ),
        }
    }
    for cameras, alignment_row in outputs["receiver_thresholds"]["by_cameras"][
        "paper_alignment"
    ].items():
        require(
            alignment_row["passes"],
            f"baseline threshold at {cameras} cam differs from paper by "
            f"{alignment_row['abs_diff']:.3f}",
        )

    # ---- 3. bin_greedy piecewise inversion at 8 and 12 cameras ---------------
    curve = service["bracket"]["curves"]["bin_greedy"]
    curve_ns = [float(value) for value in curve["n"]]
    curve_us = [float(value) for value in curve["us"]]

    def variant_threshold(cameras: int) -> float:
        budget_us = 1_000_000.0 / (cameras * FRAME_RATE_HZ)
        return invert_piecewise(curve_ns, curve_us, budget_us)

    bin_8 = variant_threshold(8)
    bin_12 = variant_threshold(12)
    json_12 = capacity["workloads"]["W4 12x300 @30Hz"]["receiver"]["32"][
        "saturation_n"
    ]
    outputs["receiver_thresholds"]["by_variant_at_8cam"] = {
        "formula": (
            "bin_greedy threshold = invert piecewise-linear "
            "service_model.bracket.curves.bin_greedy at 1/(N_cam * f)"
        ),
        "inputs": [
            "results/service_model.json::bracket.curves.bin_greedy.n",
            "results/service_model.json::bracket.curves.bin_greedy.us",
        ],
        "assumptions": {
            "variant": "bin_greedy",
            "cameras": 8,
            "frame_rate_hz": FRAME_RATE_HZ,
            "budget_us": 1_000_000.0 / (8 * FRAME_RATE_HZ),
        },
        "value": {"bin_greedy": bin_8},
        "paper_alignment": {
            "bin_greedy": check_paper(
                "8cam",
                bin_8,
                paper_number(paper_42[8]["bin_greedy"], "Table 4.2 bin_greedy at 8 cameras"),
            )
        },
        "manifest_value": "bin_greedy 250.2",
        "note": "Solved value, not a directly measured point.",
    }
    require(
        outputs["receiver_thresholds"]["by_variant_at_8cam"]["paper_alignment"][
            "bin_greedy"
        ]["passes"],
        "bin_greedy 8-camera threshold differs from paper by more than 0.1",
    )

    paper_json_12 = paper_number(paper_42[12]["json_greedy"], "Table 4.2 json_greedy at 12 cameras")
    paper_bin_12 = paper_number(paper_42[12]["bin_greedy"], "Table 4.2 bin_greedy at 12 cameras")
    max_12_diff = max(abs(json_12 - paper_json_12), abs(bin_12 - paper_bin_12))
    outputs["receiver_thresholds"]["by_variant_at_12cam"] = {
        "formula": (
            "json_greedy: capacity_map inversion at 1/(12 f); "
            "bin_greedy: invert piecewise-linear service_model curve at 1/(12 f)"
        ),
        "inputs": [
            "results/capacity_map.json::workloads.W4 12x300 @30Hz.receiver.32.saturation_n",
            "results/service_model.json::bracket.curves.bin_greedy.n",
            "results/service_model.json::bracket.curves.bin_greedy.us",
        ],
        "assumptions": {
            "cameras": 12,
            "frame_rate_hz": FRAME_RATE_HZ,
            "budget_us": 1_000_000.0 / (12 * FRAME_RATE_HZ),
        },
        "value": {"json_greedy": json_12, "bin_greedy": bin_12},
        "paper_alignment": {
            "json_greedy": check_paper("12cam", json_12, paper_json_12),
            "bin_greedy": check_paper("12cam", bin_12, paper_bin_12),
            "max_abs_diff": max_12_diff,
            "tolerance": TOL,
            "passes": max_12_diff <= TOL,
        },
        "manifest_value": (
            f"json_greedy {paper_json_12:.1f} ({json_12:.3f}); "
            f"bin_greedy {paper_bin_12:.1f} ({bin_12:.3f}); "
            f"max abs(delta) vs Table 4.2 = {max_12_diff:.3f}"
        ),
        "note": (
            "The 174.2 / 199.8 values are the Table 4.2 twelve-camera row; "
            "the stored values are the unrounded inversions."
        ),
    }
    require(
        outputs["receiver_thresholds"]["by_variant_at_12cam"]["paper_alignment"][
            "passes"
        ],
        "12-camera variant thresholds differ from Table 4.2 by more than 0.1",
    )

    # ---- 4. crossover record length ----------------------------------------
    crossover = {
        "json_greedy": rate / (12 * FRAME_RATE_HZ * json_12) - envelope,
        "bin_greedy": rate / (12 * FRAME_RATE_HZ * bin_12) - envelope,
    }
    outputs["crossover_record_bytes"] = {
        "formula": "r* = R_link / (N_cam * f * n*) - h, solved against the 12-camera receiver threshold n*",
        "inputs": [
            "results/derived_fields.json::receiver_thresholds.by_variant_at_12cam.value",
            "results/wire_bytes.json::link",
            "results/wire_bytes.json::envelope_bytes",
        ],
        "assumptions": {"cameras": 12, "frame_rate_hz": FRAME_RATE_HZ, "h": envelope},
        "value": crossover,
        "paper_alignment": {
            "json_greedy": check_paper(
                "json_greedy", crossover["json_greedy"], paper_crossover["json_greedy"]
            ),
            "bin_greedy": check_paper(
                "bin_greedy", crossover["bin_greedy"], paper_crossover["bin_greedy"]
            ),
        },
        "manifest_value": "json_greedy 163.44 B; bin_greedy 140.43 B",
        "note": "Solved values, not directly measured points.",
    }
    for variant, row in outputs["crossover_record_bytes"]["paper_alignment"].items():
        require(
            row["passes"],
            f"crossover for {variant} differs from paper by {row['abs_diff']:.3f}",
        )

    # ---- 5. implementation mean range --------------------------------------
    means = {name: row["joint_mean"] for name, row in joint["variants"].items()}
    mean_min = min(means.values())
    mean_max = max(means.values())
    outputs["implementation_mean_range"] = {
        "formula": "min/max over variants of joint_per_variant.variants.*.joint_mean",
        "inputs": [
            "results/joint_per_variant.json::variants.bin_greedy.joint_mean",
            "results/joint_per_variant.json::variants.bin_grid.joint_mean",
            "results/joint_per_variant.json::variants.json_greedy.joint_mean",
        ],
        "value": {
            "by_variant": means,
            "joint_mean_min": mean_min,
            "joint_mean_max": mean_max,
            "ratio_max_over_min": mean_max / mean_min,
            "joint_p99_max_over_impl": joint["implementation_mean_range"][
                "joint_p99_max_over_impl"
            ],
            "joint_max_over_impl": joint["implementation_mean_range"][
                "joint_max_over_impl"
            ],
        },
        "manifest_value": (
            "0.3141%-0.7715% (ratio 2.46x); p99 max 2.307%; max 3.703%"
        ),
        "note": (
            "This is the implementation spread of the joint mean receiver load, "
            "not a single 95% CI; per-implementation CIs are in "
            "joint_per_variant.variants.*.joint_mean_ci."
        ),
    }

    # ---- 6. margin at the mean density --------------------------------------
    margins = {name: 100.0 / value for name, value in means.items()}
    outputs["margin_at_mean"] = {
        "formula": "margin_x = 100 / joint_mean_pct(variant)",
        "inputs": [
            "results/joint_per_variant.json::variants.bin_greedy.joint_mean",
            "results/joint_per_variant.json::variants.bin_grid.joint_mean",
            "results/joint_per_variant.json::variants.json_greedy.joint_mean",
        ],
        "value": {
            "by_variant": margins,
            "min_x": min(margins.values()),
            "max_x": max(margins.values()),
        },
        "manifest_value": (
            "129.6x-318.4x (json_greedy 129.6x; bin_greedy 318.4x)"
        ),
        "note": "Arithmetic from the stored joint means; no separate measurement.",
    }

    # ---- 7. implementation envelope at each measured n -----------------------
    envelope_by_n: dict[str, float] = {}
    for n in (1, 4, 8, 16, 32, 64, 128, 300):
        medians = [
            micro["agg"][f"{variant}|{n}"]["median_us"]
            for variant in ("json_greedy", "bin_greedy", "bin_grid")
        ]
        envelope_by_n[str(n)] = max(medians) / min(medians)
    outputs["implementation_envelope_at_measured_n"] = {
        "formula": "max_variant(median_us at n) / min_variant(median_us at n)",
        "inputs": ["results/microbench_v2.json::agg.*.median_us"],
        "assumptions": {
            "n": [1, 4, 8, 16, 32, 64, 128, 300],
            "variants": ["json_greedy", "bin_greedy", "bin_grid"],
            "statistic": "cross-session median (agg.*.median_us)",
        },
        "value": {
            "by_n": envelope_by_n,
            "min_x": min(envelope_by_n.values()),
            "max_x": max(envelope_by_n.values()),
        },
        "manifest_value": (
            "2.44x-4.29x over the eight measured sizes "
            "(minimum at n=64, maximum at n=300)"
        ),
        "note": "The 2.44-4.29x envelope quoted in Section 4.1.",
    }

    # ---- 8. Table 4.4 joint link loads (117 / 179 objects per keyframe) -----
    joint_sums = {
        "R-mean": nuscenes["joint_sum"]["mean"],
        "R-p99": nuscenes["joint_sum"]["p99"],
        "R-max": nuscenes["joint_sum"]["max"],
    }
    joint_link: dict[str, dict[str, float]] = {}
    for row, count in joint_sums.items():
        joint_link[row] = {
            "joint_sum_per_keyframe": count,
            "32": 100.0 * FRAME_RATE_HZ * count * (32 + envelope) / rate,
            "192": 100.0 * FRAME_RATE_HZ * count * (192 + envelope) / rate,
        }
    paper_link = paper_44
    link_alignment = {
        row: {
            record: check_paper(f"{row} {record}B", joint_link[row][record], value, 0.05)
            for record, value in records.items()
        }
        for row, records in paper_link.items()
    }
    link_max_diff = max(
        cell["abs_diff"]
        for row in link_alignment.values()
        for cell in row.values()
    )
    outputs["table_4_4_joint_link_pct"] = {
        "formula": "u_link_pct = 100 * f * joint_sum * (r + h) / R_link",
        "inputs": [
            "results/nuscenes_joint.json::joint_sum.mean",
            "results/nuscenes_joint.json::joint_sum.p99",
            "results/nuscenes_joint.json::joint_sum.max",
            "results/wire_bytes.json::link",
            "results/wire_bytes.json::envelope_bytes",
        ],
        "assumptions": {
            "frame_rate_hz": FRAME_RATE_HZ,
            "record_bytes": [32, 192],
            "joint_sum_is_across_six_cameras": True,
        },
        "value": joint_link,
        "paper_reported": paper_link,
        "paper_alignment": {
            "cells": link_alignment,
            "max_abs_diff": link_max_diff,
            "tolerance": 0.05,
            "passes": link_max_diff <= 0.05,
        },
        "manifest_value": (
            "R-mean (37.2): 0.5% / 2.1%; R-p99 (117): 1.5% / 6.5%; "
            "R-max (179): 2.3% / 9.9% (32 B / 192 B)"
        ),
        "note": (
            "Observed joint rows use the joint object sum per keyframe "
            "(117 / 179 across six cameras), NOT the capacity_map single-camera "
            "proxy rows at n=30/77."
        ),
    }
    require(
        outputs["table_4_4_joint_link_pct"]["paper_alignment"]["passes"],
        f"Table 4.4 joint link loads differ from paper by {link_max_diff:.3f}",
    )

    # ---- 9. provenance of every input file ---------------------------------
    inputs_files = {
        name: file_stamp(name)
        for name in (
            "wire_bytes.json",
            "capacity_map.json",
            "service_model.json",
            "joint_per_variant.json",
            "nuscenes_joint.json",
            "microbench_v2.json",
        )
    }

    return {
        "schema_version": 1,
        "generated_by": "analysis/derive_fields.py",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "purpose": (
            "Materialise every derived quantity cited in docs/RESULT-MANIFEST.md "
            "so that the manifest row is a field reference, not prose arithmetic."
        ),
        "constants": {
            "frame_rate_hz": FRAME_RATE_HZ,
            "envelope_bytes": envelope,
            "link_bytes_per_s": rate,
            "link_source_string": rate_raw,
            "link_0p90_already_applied": True,
            "paper": "paper/MANUSCRIPT.md",
        },
        "inputs_files": inputs_files,
        **outputs,
    }


def main() -> int:
    try:
        document = build()
    except DeriveError as exc:
        print(f"DERIVE FAILED: {exc}", file=sys.stderr)
        return 1

    OUT.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print("derive_fields.py — derived quantities materialised")
    print(f"output: {OUT.relative_to(ROOT).as_posix()}")
    print()
    print(f"{'field':<58} {'value':>28}")
    print("-" * 88)
    rows = [
        ("link_caps.objects_per_camera.6.32", document["link_caps"]["objects_per_camera"]["value"]["6"]["32"]),
        ("link_caps.objects_per_camera.6.192", document["link_caps"]["objects_per_camera"]["value"]["6"]["192"]),
        ("link_caps.objects_per_camera.12.32", document["link_caps"]["objects_per_camera"]["value"]["12"]["32"]),
        ("link_caps.objects_per_camera.12.192", document["link_caps"]["objects_per_camera"]["value"]["12"]["192"]),
        ("receiver_thresholds.by_cameras.5", document["receiver_thresholds"]["by_cameras"]["value"]["5"]),
        ("receiver_thresholds.by_cameras.6", document["receiver_thresholds"]["by_cameras"]["value"]["6"]),
        ("receiver_thresholds.by_cameras.8", document["receiver_thresholds"]["by_cameras"]["value"]["8"]),
        ("receiver_thresholds.by_cameras.12", document["receiver_thresholds"]["by_cameras"]["value"]["12"]),
        ("receiver_thresholds.by_variant_at_8cam.bin_greedy", document["receiver_thresholds"]["by_variant_at_8cam"]["value"]["bin_greedy"]),
        ("receiver_thresholds.by_variant_at_12cam.json_greedy", document["receiver_thresholds"]["by_variant_at_12cam"]["value"]["json_greedy"]),
        ("receiver_thresholds.by_variant_at_12cam.bin_greedy", document["receiver_thresholds"]["by_variant_at_12cam"]["value"]["bin_greedy"]),
        ("crossover_record_bytes.json_greedy", document["crossover_record_bytes"]["value"]["json_greedy"]),
        ("crossover_record_bytes.bin_greedy", document["crossover_record_bytes"]["value"]["bin_greedy"]),
        ("implementation_mean_range.joint_mean_min", document["implementation_mean_range"]["value"]["joint_mean_min"]),
        ("implementation_mean_range.joint_mean_max", document["implementation_mean_range"]["value"]["joint_mean_max"]),
        ("margin_at_mean.min_x", document["margin_at_mean"]["value"]["min_x"]),
        ("margin_at_mean.max_x", document["margin_at_mean"]["value"]["max_x"]),
        ("implementation_envelope_at_measured_n.min_x", document["implementation_envelope_at_measured_n"]["value"]["min_x"]),
        ("implementation_envelope_at_measured_n.max_x", document["implementation_envelope_at_measured_n"]["value"]["max_x"]),
        ("table_4_4_joint_link_pct.R-p99.32", document["table_4_4_joint_link_pct"]["value"]["R-p99"]["32"]),
        ("table_4_4_joint_link_pct.R-p99.192", document["table_4_4_joint_link_pct"]["value"]["R-p99"]["192"]),
        ("table_4_4_joint_link_pct.R-max.32", document["table_4_4_joint_link_pct"]["value"]["R-max"]["32"]),
        ("table_4_4_joint_link_pct.R-max.192", document["table_4_4_joint_link_pct"]["value"]["R-max"]["192"]),
    ]
    for name, value in rows:
        print(f"{name:<58} {value:>28.6f}")
    print()
    print("paper alignment checks:")
    for label, rows_alignment in (
        ("Table 4.2 baseline", document["receiver_thresholds"]["by_cameras"]["paper_alignment"]),
        ("Table 4.2 bin_greedy 8 cam", document["receiver_thresholds"]["by_variant_at_8cam"]["paper_alignment"]),
        ("Table 4.2 12 cam", document["receiver_thresholds"]["by_variant_at_12cam"]["paper_alignment"]),
        ("crossover", document["crossover_record_bytes"]["paper_alignment"]),
        ("Table 4.4 joint link", document["table_4_4_joint_link_pct"]["paper_alignment"]),
    ):
        if "passes" in rows_alignment:
            print(f"  {label:<32} max|diff| <= tol: {rows_alignment['passes']}")
        else:
            ok = all(
                cell["passes"]
                for cell in rows_alignment.values()
                if isinstance(cell, dict)
            )
            print(f"  {label:<32} all cells within tolerance: {ok}")
    print()
    print("result: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
