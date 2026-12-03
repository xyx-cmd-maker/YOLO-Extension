#!/usr/bin/env python3
"""capacity_leverage.py -- conditioning of the inverse capacity problem.

The utilisation inequality is *forward*: given a service model and a workload,
decide feasibility.  The audit solves the *inverse*: given the measured curve and
a reliability target, what density and what camera count are admissible.  This
script measures how well that inverse is conditioned -- which factors move the
answer and by how much -- so that the transferable content of the audit can be
stated as numbers rather than as prose.

Objects
-------
density frontier    n*(N) = S^{-1}(C / (N f))        [objects per camera]
capacity frontier   N*(n) = C / (f S(n))             [cameras]

They are reciprocal inversions of one frontier, so with gamma the local log-log
exponent of the measured curve,

    d ln n*/d ln N = -1/gamma          d ln N*/d ln n = -gamma

and gamma = 1 (a constant per-object cost) is the classical special case.

Checks
------
C1  six -> twelve cameras: the measured threshold ratio against the -1/gamma law
    and against the linear-cost model.
C2  host shift AMD64 -> dev kit: predicted from the kit's own measured cost at
    the AMD64 crossing with exponent 1/gamma, against the measured ratio.
C3  detector density: the capacity ratio across two densities implies an
    exponent; compared with the exponent measured directly on the curve.
C4  reliability: N f E[S] <= 1 read as a capacity, and the per-frame overload
    probability at exactly that capacity, against the capacity at which no
    aligned frame exceeds the period.
C5  leverage of each factor on the frontier coordinate.

Reads
    results/microbench_v2.json, arm_microbench_v2.json, rdk_s100p_microbench_v2.json
    results/nuscenes_joint.npz          (34149 x 6 per-camera object counts)
    results/detector_counts.json
Writes
    results/capacity_leverage.json
    results/capacity_leverage.md

Run:  python analysis/capacity_leverage.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = ROOT / "results"

sys.path.insert(0, str(HERE))
from regime_boundary import (  # noqa: E402
    CAM_COUNTS,
    CORES,
    F_HZ,
    KNOTS,
    LABEL,
    VARIANTS,
    global_gamma,
    invert,
    load_curves,
    segment_gamma,
    service_at,
    slope_at,
)

Z95 = 1.959963984540054
DENSITY_MEAN, DENSITY_P99, DENSITY_MAX = 6.2, 30.0, 77.0   # Table 3.3, per camera
RECORD_CAP = {"r32_12cam": 651.0, "r192_12cam": 150.0}     # Sec. 4.3, objects/camera


def capacity_of_density(s_knots: np.ndarray, n: float) -> float:
    """N*(n) = C / (f S(n)): cameras one core supports at a fixed density."""
    return 1e6 * CORES / (F_HZ * float(service_at(n, s_knots)))


# ---------------------------------------------------------------- C1 / C2 / elasticity
def elasticity(curves: dict) -> dict:
    """Measured thresholds, local exponents and the two predicted ratios."""
    table = []
    for host in curves:
        for v in VARIANTS:
            s = curves[host][v]
            row = {"host": host, "variant": v, "global_gamma": global_gamma(s), "n_star": {}}
            for n_cam in CAM_COUNTS:
                budget = 1e6 * CORES / (n_cam * F_HZ)
                inv = invert(s, budget)
                row["n_star"][str(n_cam)] = inv["n"]
                if inv["n"] is not None:
                    row[f"gamma_local@{n_cam}"] = segment_gamma(inv["n"], s)
                    row[f"loglog_slope@{n_cam}"] = float(
                        inv["n"] * slope_at(inv["n"], s) / s_at(inv["n"], s)
                    )
            table.append(row)

    def get(host, v, n_cam):
        for r in table:
            if r["host"] == host and r["variant"] == v:
                return r["n_star"][str(n_cam)]
        return None

    # ---- C1: six -> twelve cameras, baseline (the only variant resolved at 6)
    n6, n12 = get("amd64", "json_greedy", 6), get("amd64", "json_greedy", 12)
    gam6 = segment_gamma(n6, curves["amd64"]["json_greedy"])
    c1 = {
        "measured": n12 / n6,
        "law_minus_one_over_gamma": 2.0 ** (-1.0 / gam6),
        "linear_cost_gamma_one": 0.5,
        "gamma_local": gam6,
        "n_star_6": n6,
        "n_star_12": n12,
    }
    c1["law_error_pct"] = 100.0 * (c1["law_minus_one_over_gamma"] / c1["measured"] - 1.0)
    c1["linear_error_pct"] = 100.0 * (0.5 / c1["measured"] - 1.0)

    # ---- C2: host shift at six cameras, calibrated at the AMD64 crossing
    c2 = {"rows": []}
    s_ref = curves["amd64"]["json_greedy"]
    for host in ("arm64", "rdk"):
        n_h = get(host, "json_greedy", 6)
        if n_h is None:
            continue
        s_h = curves[host]["json_greedy"]
        ratio_meas = n_h / n6
        speed = float(service_at(n6, s_ref)) / float(service_at(n6, s_h))  # >1 if host faster
        gam = segment_gamma(n6, s_ref)
        pred = speed ** (1.0 / gam)
        c2["rows"].append(
            {
                "host": host,
                "n_star_6": n_h,
                "measured_ratio": ratio_meas,
                "speed_ratio_at_crossing": speed,
                "gamma_local": gam,
                "predicted_ratio": pred,
                "error_pct": 100.0 * (pred / ratio_meas - 1.0),
            }
        )

    # ---- reciprocity: the two inversions are reciprocal
    recip = []
    for host in curves:
        for v in VARIANTS:
            s = curves[host][v]
            n_cam = 6
            budget = 1e6 * CORES / (n_cam * F_HZ)
            inv = invert(s, budget)
            if inv["n"] is None:
                continue
            gam = segment_gamma(inv["n"], s)
            recip.append(
                {
                    "host": host,
                    "variant": v,
                    "dln_n_over_dln_N": -1.0 / gam,
                    "dln_N_over_dln_n": -gam,
                    "product": (-1.0 / gam) * (-gam),
                }
            )

    return {"table": table, "C1_six_to_twelve": c1, "C2_host_shift": c2, "reciprocity": recip}


def s_at(n: float, s_knots: np.ndarray) -> float:
    return float(service_at(n, s_knots))


# ---------------------------------------------------------------- C3 detector density
def detector_exponent() -> dict:
    blob = json.loads((RESULTS / "detector_counts.json").read_text(encoding="utf-8"))
    cap = blob["capacity"]["amd64"]
    rows = []
    for v in VARIANTS:
        c_mean = cap[v]["mean"]["max_cameras_at_30hz"]
        c_p99 = cap[v]["p99"]["max_cameras_at_30hz"]
        d_mean = cap[v]["mean"]["n"]
        d_p99 = cap[v]["p99"]["n"]
        rows.append(
            {
                "variant": v,
                "density_ratio": d_p99 / d_mean,
                "capacity_ratio": c_mean / c_p99,
                "implied_gamma": math.log(c_mean / c_p99) / math.log(d_p99 / d_mean),
            }
        )
    curves, _ = load_curves()
    for r in rows:
        r["curve_global_gamma"] = global_gamma(curves["amd64"][r["variant"]])
        r["error_pct"] = 100.0 * (r["implied_gamma"] / r["curve_global_gamma"] - 1.0)
    return {"rows": rows}


# ---------------------------------------------------------------- C4 reliability
def reliability(curves: dict, wl: dict) -> dict:
    """Utilisation read as a reliability condition, under equal sharing of the period.

    If the stage gives each of N cameras 1/N of the period (the scheduling
    assumption that makes a per-camera budget meaningful), camera k misses when
    S(n_k) > T/N, i.e. when n_k > n*(N).  The miss probability is then exactly the
    upper tail of the measured per-camera count distribution at that threshold,
    with no simulation.  FIFO is worse for the late-served cameras, so these are
    optimistic figures.
    """
    counts = wl["counts"]                                   # (frames, 6)
    per_cam_counts = counts.ravel()
    n_frames = counts.size
    out = {}
    for host in ("amd64", "rdk"):
        s = curves[host]["json_greedy"]
        e_s = float(service_at(per_cam_counts, s).mean())
        # capacity at which the mean load equals one core
        n_mean_capacity = 1e6 * CORES / (F_HZ * e_s)
        # the density whose service cost equals the mean cost: the threshold the
        # mean-load capacity actually imposes
        n_star_at_mean = invert(s, e_s)["n"]
        p_miss_at_mean = float((per_cam_counts > n_star_at_mean).mean())
        # capacity at the largest observed density: no camera can exceed its share
        n_max_density = float(per_cam_counts.max())
        n_zero = 1e6 * CORES / (F_HZ * float(service_at(n_max_density, s)))
        e_map = {}
        for eps in (0.5, 0.25, 0.1, 0.05, 0.01, 1e-3):
            q = float(np.quantile(per_cam_counts, 1.0 - eps))
            e_map[f"{eps:g}"] = {
                "quantile_density": q,
                "capacity_cameras": 1e6 * CORES / (F_HZ * float(service_at(q, s))),
            }
        out[host] = {
            "E_service_us_per_camera": e_s,
            "mean_capacity_cameras": n_mean_capacity,
            "density_at_mean_capacity": n_star_at_mean,
            "p_miss_at_mean_capacity": p_miss_at_mean,
            "max_observed_density": n_max_density,
            "zero_miss_capacity_cameras": n_zero,
            "ratio_mean_to_zero_miss": n_mean_capacity / n_zero,
            "e_capacity": e_map,
        }
    out["n_camera_frames"] = int(n_frames)
    return out


# ---------------------------------------------------------------- C5 leverage
def leverage(curves: dict, rel: dict) -> dict:
    """Multiplier each factor applies to the frontier coordinate, larger = larger effect."""
    s_json = curves["amd64"]["json_greedy"]
    s_grid = curves["amd64"]["bin_grid"]
    s_kit = curves["rdk"]["json_greedy"]
    n6 = invert(s_json, 1e6 / (6 * F_HZ))["n"]
    n12 = invert(s_json, 1e6 / (12 * F_HZ))["n"]
    return {
        "capacity_cameras": {
            "tail_mean_to_p99_density": capacity_of_density(s_json, DENSITY_MEAN)
            / capacity_of_density(s_json, DENSITY_P99),
            "tail_mean_to_max_density": capacity_of_density(s_json, DENSITY_MEAN)
            / capacity_of_density(s_json, DENSITY_MAX),
            "reliability_mean_load_to_no_miss": rel["amd64"]["ratio_mean_to_zero_miss"],
            "implementation_grid_over_json_at_p99": capacity_of_density(s_grid, DENSITY_P99)
            / capacity_of_density(s_json, DENSITY_P99),
            "host_amd64_over_kit_at_6cam": n6 / invert(s_kit, 1e6 / (6 * F_HZ))["n"],
        },
        "density_objects": {
            "record_32_over_192B_at_12cam": RECORD_CAP["r32_12cam"] / RECORD_CAP["r192_12cam"],
            "cameras_6_over_12_baseline": n6 / n12,
        },
    }


# ---------------------------------------------------------------- report
def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    curves, _per_session = load_curves()
    z = np.load(RESULTS / "nuscenes_joint.npz", allow_pickle=True)
    wl = {"counts": z["counts"].astype(float), "n_keyframes": int(z["counts"].shape[0])}

    el = elasticity(curves)
    det = detector_exponent()
    rel = reliability(curves, wl)
    lev = leverage(curves, rel)

    payload = {
        "meta": {
            "generated_by": "analysis/capacity_leverage.py",
            "f_hz": F_HZ,
            "cores": CORES,
            "service_at": "piecewise linear between the eight measured knots, held at S(300) above",
            "density_convention": "per-camera uniform, Table 3.3 (mean 6.2, p99 30, max 77)",
            "overload_convention": "aligned six-camera keyframes, resampled as 6m cameras; per-frame demand > period",
            "n_keyframes": wl["n_keyframes"],
        },
        "elasticity": el,
        "detector_exponent": det,
        "reliability": rel,
        "leverage": lev,
    }
    (RESULTS / "capacity_leverage.json").write_text(
        json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8"
    )

    c1, c2 = el["C1_six_to_twelve"], el["C2_host_shift"]
    L = []
    L.append("# Conditioning of the inverse capacity problem\n")
    L.append("Generated by `analysis/capacity_leverage.py` from the measured service curves")
    L.append("and the joint nuScenes keyframe workload.  Python floats as computed; no rounding")
    L.append("in the JSON.\n")

    L.append("## C1  Six -> twelve cameras (reference AMD64, JSON-greedy)\n")
    L.append("| quantity | value |")
    L.append("|---|---:|")
    L.append(f"| measured n*(6), n*(12) | {c1['n_star_6']:.1f}, {c1['n_star_12']:.1f} objects/camera |")
    L.append(f"| measured ratio n*(12)/n*(6) | {c1['measured']:.4f} |")
    L.append(f"| law 2^(-1/gamma), gamma = {c1['gamma_local']:.3f} | {c1['law_minus_one_over_gamma']:.4f} "
             f"({c1['law_error_pct']:+.1f}%) |")
    L.append(f"| linear-cost model (gamma = 1) | {c1['linear_cost_gamma_one']:.4f} "
             f"({c1['linear_error_pct']:+.1f}%) |")
    L.append("")

    L.append("## C2  Host shift at six cameras, calibrated at the AMD64 crossing\n")
    L.append("| host | n*(6) | measured ratio | speed ratio at n*(6) | gamma | predicted | error |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for r in c2["rows"]:
        L.append(f"| {r['host']} | {r['n_star_6']:.1f} | {r['measured_ratio']:.4f} | "
                 f"{r['speed_ratio_at_crossing']:.4f} | {r['gamma_local']:.3f} | "
                 f"{r['predicted_ratio']:.4f} | {r['error_pct']:+.1f}% |")
    L.append("")

    L.append("## C3  Detector density: capacity ratio across two densities\n")
    L.append("| variant | density ratio | capacity ratio | implied gamma | curve gamma (n>=32) | error |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for r in det["rows"]:
        L.append(f"| {LABEL[r['variant']]} | {r['density_ratio']:.2f}x | {r['capacity_ratio']:.2f}x | "
                 f"{r['implied_gamma']:.3f} | {r['curve_global_gamma']:.3f} | {r['error_pct']:+.1f}% |")
    L.append("")

    L.append("## C4  Reliability: the utilisation condition read as a miss probability\n")
    L.append("Equal sharing of the period: camera k misses when its service demand exceeds "
             "T/N.  No simulation.\n")
    L.append("| host | E[S] us | N at N*f*E[S]=1 | density there | P(miss) there | "
             "N with no miss | ratio |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for host in ("amd64", "rdk"):
        r = rel[host]
        L.append(f"| {host} | {r['E_service_us_per_camera']:.2f} | "
                 f"{r['mean_capacity_cameras']:.1f} | {r['density_at_mean_capacity']:.2f} | "
                 f"{r['p_miss_at_mean_capacity']:.3f} | {r['zero_miss_capacity_cameras']:.1f} | "
                 f"{r['ratio_mean_to_zero_miss']:.2f}x |")
    L.append("")
    L.append(f"Per-camera counts: {rel['n_camera_frames']} camera frames.  "
             "Capacity at a per-camera miss probability eps (AMD64, JSON-greedy):\n")
    L.append("| eps | density quantile | cameras |")
    L.append("|---|---:|---:|")
    for eps, row in rel["amd64"]["e_capacity"].items():
        L.append(f"| {eps} | {row['quantile_density']:.0f} | {row['capacity_cameras']:.0f} |")
    L.append("")

    L.append("## C5  Leverage of each factor on the frontier (larger = larger effect)\n")
    L.append("| factor | multiplier |")
    L.append("|---|---:|")
    for k, v in lev["capacity_cameras"].items():
        L.append(f"| capacity: {k} | {v:.2f}x |")
    for k, v in lev["density_objects"].items():
        L.append(f"| density: {k} | {v:.2f}x |")
    L.append("")

    (RESULTS / "capacity_leverage.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    print("\n".join(L))
    print(f"wrote {RESULTS / 'capacity_leverage.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
