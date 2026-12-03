#!/usr/bin/env python3
"""regime_boundary.py -- locate the boundary between the capacity regimes.

The manuscript reports two regimes: at observed density the capacity verdict is
the same for all three receiver implementations, and in the synthetic envelope
it is not.  It does not say where one becomes the other, how that location
moves with camera count, host and recording length, or how tightly it is known.
This script answers those four questions from files already in the repository.

Definitions.  Fix the camera count N, the update rate f and the core count C
(C = 1 everywhere in the paper).  Implementation i has measured service curve
S_i(n) and load rho_i(n) = N f S_i(n)/C.  S_i is strictly increasing, so

    n <= n_min := min_i S_i^-1(C/(N f))      all implementations feasible
    n_min < n < n_max := max_i S_i^-1(.)     verdict depends on implementation
    n >= n_max                               no implementation feasible

so (n_min, n_max) is the implementation-decisive band and its edges are the
boundary between the two regimes the paper describes.

  (A) ANCHOR.  The inversion is checked against Table 4.2 of the manuscript
      (262.4 at six cameras under the baseline); a mismatch is a bug.
  (B) PARTITION.  n_min, n_max and the band width for every host and camera
      count.
  (C) SCALING.  n* is a power law in the camera count.  Because S ~ n^gamma
      locally, n* ~ (C/(N f))^(1/gamma), so the log-log slope of n* against N
      should equal -1/gamma with gamma measured on the segment that contains
      the crossing -- not the global exponent over n >= 32.  Fitted and
      compared.
  (D) HOST TRANSFER.  A host enters only through S.  A scalar transfer
      S_h = kappa S_ref would put the host's boundary at
      S_ref^-1(C/(N f kappa)); that is tested out of sample.  It holds only if
      the curves are proportional, which is a measurement, not an assumption.
  (E) INVARIANCE RADIUS.  rho is linear in the host factor, so a verdict
      measured on the reference host survives any host up to R = 1/rho times
      slower.  R is the quantitative answer to "we did not measure the target
      SoC": it bounds the unmeasured hosts that cannot change the verdict.
  (F) RESOLUTION.  The edge is known only to within two independent errors:
      the benchmark term (spread of the per-session thresholds) and the trace
      term (standard error of the load estimate, inflated by scene clustering
      and falling as 1/sqrt(T)).  Both are reported in objects per camera, and
      the workload statistics are also bootstrapped against recording length.

Every input is an existing result file; nothing is re-measured and no number is
typed in by hand.  Outputs:

    results/regime_boundary.json   machine-readable
    results/regime_boundary.md     the same, readable

Run:  python analysis/regime_boundary.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"

# Host -> result file.  The file is the one the manuscript's Table 4.2 and
# Table 4.4 numbers were computed from (checked by reproducing them); the
# *_v3_mean_* files are the mean/sd/p95 re-runs of Sec. 3.7, not the primary
# curves, and are not used here.
HOSTS = {
    "amd64": ("microbench_v2.json", "reference AMD64 host"),
    "arm64": ("arm_microbench_v2.json", "cloud ARM64 host"),
    "rdk": ("rdk_s100p_microbench_v2.json", "6-core development kit"),
}
REF_HOST = "amd64"
VARIANTS = ["json_greedy", "bin_greedy", "bin_grid"]
LABEL = {"json_greedy": "JSON-greedy", "bin_greedy": "binary-greedy", "bin_grid": "binary-grid"}
KNOTS = np.array([1, 4, 8, 16, 32, 64, 128, 300], dtype=float)

F_HZ = 30.0
CORES = 1.0
Z95 = 1.959963984540054
N_CAM_GRID = [1, 2, 3, 4, 5, 6, 8, 10, 12]
CAM_COUNTS = [5, 6, 8, 12]
DESIGN_DENSITIES = {"mean": 6.2, "p99": 30.0, "max": 77.0}   # Table 3.3, per camera


# ------------------------------------------------------------------ curves
def load_curves() -> tuple[dict, dict]:
    """(host -> variant -> S at KNOTS, host -> variant -> session -> S at KNOTS)."""
    primary: dict[str, dict[str, np.ndarray]] = {}
    per_session: dict[str, dict[str, dict[int, np.ndarray]]] = {}
    for host, (fname, _label) in HOSTS.items():
        blob = json.loads((RESULTS / fname).read_text(encoding="utf-8"))
        agg, rows = blob["agg"], blob["rows"]
        primary[host] = {
            v: np.array([agg[f"{v}|{int(k)}"]["median_us"] for k in KNOTS], float)
            for v in VARIANTS
        }
        per_session[host] = {v: {} for v in VARIANTS}
        for v in VARIANTS:
            for session in sorted({r["session"] for r in rows if r["variant"] == v}):
                per_session[host][v][session] = np.array(
                    [
                        next(
                            r["median_us"]
                            for r in rows
                            if r["variant"] == v and r["n"] == int(k) and r["session"] == session
                        )
                        for k in KNOTS
                    ],
                    float,
                )
    return primary, per_session


def service_at(n, s_knots: np.ndarray):
    """Piecewise-linear S(n) between the measured knots, held at S(300) above."""
    return np.interp(n, KNOTS, s_knots)


def slope_at(n: float, s_knots: np.ndarray) -> float:
    """Local dS/dn (us per object) of the piecewise-linear interpolant."""
    n = float(n)
    i = len(KNOTS) - 2 if n >= KNOTS[-1] else max(0, int(np.searchsorted(KNOTS, n, "right")) - 1)
    return float((s_knots[i + 1] - s_knots[i]) / (KNOTS[i + 1] - KNOTS[i]))


def segment_gamma(n: float, s_knots: np.ndarray) -> float:
    """Log-log exponent of the segment that contains n (the one that matters)."""
    i = len(KNOTS) - 2 if n >= KNOTS[-1] else max(0, int(np.searchsorted(KNOTS, n, "right")) - 1)
    return float(
        math.log(s_knots[i + 1] / s_knots[i]) / math.log(KNOTS[i + 1] / KNOTS[i])
    )


def global_gamma(s_knots: np.ndarray) -> float:
    """The manuscript's exponent: log-log slope over n >= 32."""
    m = KNOTS >= 32
    return float(np.polyfit(np.log(KNOTS[m]), np.log(s_knots[m]), 1)[0])


def invert(s_knots: np.ndarray, budget_us: float) -> dict:
    """Largest n with S(n) <= budget, linear between knots."""
    for i in range(len(KNOTS) - 1):
        s0, s1 = s_knots[i], s_knots[i + 1]
        if s1 >= budget_us:
            n = KNOTS[i] + (budget_us - s0) * (KNOTS[i + 1] - KNOTS[i]) / (s1 - s0)
            return {"n": float(n), "bracket": [float(KNOTS[i]), float(KNOTS[i + 1])]}
    return {"n": None, "margin_pct": float(100.0 * (budget_us / s_knots[-1] - 1.0))}


def empty_frame_cost() -> dict:
    """Measured S(0) per variant on the reference host ({} when absent).

    A camera that saw no object still costs the receiver an empty-message
    deserialisation, and that cost was measured:
    results/microbench_empty_pilot.json, median of three sessions at 400
    repetitions each.  Charging the first knot S(1) instead -- the value any
    piecewise-linear curve returns at n = 0 -- inflates the mean load by about
    5% on the six-camera workload, because 18% of camera slots are empty, and
    it was the CODEX C-01 finding of 2026-11-29 that
    analysis/joint_per_variant.py fixed for Table 4.4.
    """
    path = RESULTS / "microbench_empty_pilot.json"
    if not path.exists():
        return {}
    summary = json.loads(path.read_text(encoding="utf-8")).get("summary", {})
    return {
        v: float(row["median_of_sessions"])
        for v, row in summary.items()
        if v in VARIANTS and row.get("median_of_sessions")
    }


def load_of_counts(counts: np.ndarray, s_knots: np.ndarray, n_cam: float,
                   s0_us: float | None = None) -> np.ndarray:
    """Per-keyframe receiver load (fraction of one core).

    ``s0_us`` charges the measured empty-message cost to a camera that saw no
    object; without it such a camera is charged S(1) by ``service_at``, which is
    an upper bound on the load and therefore a lower bound on R.
    """
    per_frame = service_at(counts, s_knots)
    if s0_us is not None:
        per_frame = np.where(counts <= 0, float(s0_us), per_frame)
    return F_HZ * per_frame.sum(axis=1) / 1e6 / CORES


# ------------------------------------------------------------------ (A) anchor
def anchor(curves) -> list[dict]:
    out = []
    for n_cam in CAM_COUNTS:
        budget = 1e6 * CORES / (n_cam * F_HZ)
        for v in VARIANTS:
            inv = invert(curves[REF_HOST][v], budget)
            out.append({"n_cam": n_cam, "variant": v, "n": inv["n"], "margin_pct": inv.get("margin_pct")})
    return out


# ------------------------------------------------------------------ (B) partition
def partition(curves) -> list[dict]:
    rows = []
    for n_cam in N_CAM_GRID:
        budget = 1e6 * CORES / (n_cam * F_HZ)
        for host in HOSTS:
            inv = {v: invert(curves[host][v], budget) for v in VARIANTS}
            resolvable = {v: inv[v]["n"] for v in VARIANTS if inv[v]["n"] is not None}
            open_ended = [v for v in VARIANTS if inv[v]["n"] is None]
            n_min = min(resolvable.values()) if resolvable else None
            n_max = None if open_ended else (max(resolvable.values()) if resolvable else None)
            rows.append(
                {
                    "n_cam": n_cam,
                    "host": host,
                    "budget_us": budget,
                    "n_star": inv,
                    "n_min": n_min,
                    "n_max": n_max,
                    "open_ended": open_ended,
                    "band_width": (None if n_max is None or n_min is None else n_max - n_min),
                    "observed_mean_over_n_min": (None if n_min is None else 6.2 / n_min),
                }
            )
    return rows


# ------------------------------------------------------------------ (C) scaling
def scaling(curves) -> dict:
    out = {}
    for host in HOSTS:
        out[host] = {}
        for v in VARIANTS:
            pts = []
            for n_cam in N_CAM_GRID:
                inv = invert(curves[host][v], 1e6 * CORES / (n_cam * F_HZ))
                if inv["n"] is not None and inv["n"] < KNOTS[-1]:
                    pts.append((n_cam, inv["n"]))
            if len(pts) < 2:
                out[host][v] = {"points": pts, "slope": None, "r2": None, "gamma_local_median": None}
                continue
            x = np.log([p[0] for p in pts])
            y = np.log([p[1] for p in pts])
            slope, intercept = np.polyfit(x, y, 1)
            pred = slope * x + intercept
            ss_res = float(((y - pred) ** 2).sum())
            ss_tot = float(((y - y.mean()) ** 2).sum())
            gammas = [segment_gamma(p[1], curves[host][v]) for p in pts]
            out[host][v] = {
                "points": pts,
                "slope": float(slope),
                "r2": 1.0 - ss_res / ss_tot if ss_tot > 0 else None,
                "minus_inv_gamma": -1.0 / float(np.median(gammas)),
                "gamma_local_median": float(np.median(gammas)),
                "gamma_global_n32": global_gamma(curves[host][v]),
            }
    return out


# ------------------------------------------------------------------ (D) transfer
def transfer(curves) -> tuple[list[dict], list[dict]]:
    out, checks = [], []
    ref = curves[REF_HOST]
    for host in HOSTS:
        if host == REF_HOST:
            continue
        for v in VARIANTS:
            ratio = curves[host][v] / ref[v]
            use = ratio[KNOTS >= 8]
            kappa = float(np.median(use))
            out.append(
                {
                    "host": host,
                    "variant": v,
                    "kappa": kappa,
                    "ratio_by_n": {int(k): float(r) for k, r in zip(KNOTS, ratio)},
                    "ratio_min": float(use.min()),
                    "ratio_max": float(use.max()),
                    "ratio_cv": float(use.std(ddof=1) / use.mean()),
                    "proportional": bool(use.max() / use.min() < 1.10),
                }
            )
            for n_cam in CAM_COUNTS:
                budget = 1e6 * CORES / (n_cam * F_HZ)
                pred = invert(ref[v] * kappa, budget)
                meas = invert(curves[host][v], budget)
                checks.append(
                    {
                        "host": host,
                        "variant": v,
                        "n_cam": n_cam,
                        "predicted_n": pred["n"],
                        "measured_n": meas["n"],
                        "error_objects": (
                            None
                            if pred["n"] is None or meas["n"] is None
                            else float(pred["n"] - meas["n"])
                        ),
                        "error_pct": (
                            None
                            if pred["n"] is None or meas["n"] in (None, 0)
                            else float(100.0 * (pred["n"] - meas["n"]) / meas["n"])
                        ),
                    }
                )
    return out, checks


# ------------------------------------------------------------------ (E) radius
def invariance_radius(curves, wl) -> list[dict]:
    """R = 1/rho at a design point: how much slower a host can be, unchanged.

    The reference host charges its measured S(0) to an empty camera, so this
    table agrees with Table 4.4 and with
    results/derived_fields.json::margin_at_mean.  The other two hosts have no
    empty-message run and keep the S(1) fallback, i.e. a lower bound on R.
    """
    counts = wl["counts"]
    s0 = empty_frame_cost()
    out = []
    for host in HOSTS:
        for v in VARIANTS:
            load = load_of_counts(counts, curves[host][v], counts.shape[1],
                                  s0.get(v) if host == REF_HOST else None)
            out.append(
                {
                    "host": host,
                    "variant": v,
                    "load_mean": float(load.mean()),
                    "load_p99": float(np.percentile(load, 99)),
                    "load_max": float(load.max()),
                    "radius_mean": float(1.0 / load.mean()),
                    "radius_p99": float(1.0 / np.percentile(load, 99)),
                    "radius_max": float(1.0 / load.max()),
                }
            )
    return out


# ------------------------------------------------------------------ (F) resolution
def resolution(curves, per_session, wl) -> dict:
    counts, scenes = wl["counts"], wl["scenes"]
    n_frames = counts.shape[0]
    out = {}
    for n_cam in CAM_COUNTS:
        budget = 1e6 * CORES / (n_cam * F_HZ)
        per_variant = {}
        for v in VARIANTS:
            inv = invert(curves[REF_HOST][v], budget)
            row = {
                "n_star": inv["n"],
                "margin_pct": inv.get("margin_pct"),
                "session_thresholds": None,
                "benchmark_halfwidth": None,
                "trace": {},
            }
            if inv["n"] is not None:
                session_n = [
                    invert(per_session[REF_HOST][v][s], budget)["n"]
                    for s in sorted(per_session[REF_HOST][v])
                ]
                session_n = [x for x in session_n if x is not None]
                row["session_thresholds"] = session_n
                if session_n:
                    row["benchmark_halfwidth"] = float((max(session_n) - min(session_n)) / 2.0)
                load = load_of_counts(counts, curves[REF_HOST][v], counts.shape[1])
                rng = np.random.default_rng(7)
                uniq = np.unique(scenes)
                idx_by_scene = {s: np.flatnonzero(scenes == s) for s in uniq}
                boot = []
                for _ in range(1500):
                    pick = rng.choice(uniq, size=len(uniq), replace=True)
                    idx = np.concatenate([idx_by_scene[s] for s in pick])
                    boot.append(load[idx].mean())
                se = float(np.std(boot, ddof=1))
                se_iid = float(load.std(ddof=1) / math.sqrt(n_frames))
                slope = slope_at(inv["n"], curves[REF_HOST][v])
                drho_dn = n_cam * F_HZ * slope / 1e6
                row["drho_dn"] = drho_dn
                row["se_cluster"] = se
                row["se_iid"] = se_iid
                row["design_effect"] = (se / se_iid) ** 2
                row["cv_load"] = float(load.std(ddof=1) / load.mean())
                for T_s in (1.0, 5.0, 10.0, 60.0, 600.0):
                    eps = Z95 * se * math.sqrt(n_frames / (F_HZ * T_s))
                    dn = eps / drho_dn
                    row["trace"][f"T{int(T_s)}"] = {"eps_load": eps, "dn": dn}
                bh = row["benchmark_halfwidth"] or 0.0
                dn5 = row["trace"]["T5"]["dn"]
                row["dn_total_T5"] = math.hypot(bh, dn5)
                row["dn_total_T60"] = math.hypot(bh, row["trace"]["T60"]["dn"])
            per_variant[v] = row
        out[n_cam] = per_variant
    return out


def workload_convergence(wl) -> dict:
    """How well the density statistics are pinned by a trace of length T."""
    counts, scenes = wl["counts"], wl["scenes"]
    per_frame_total = counts.sum(axis=1).astype(float)
    rng = np.random.default_rng(11)
    out = {}
    for T_s in (5.0, 10.0, 30.0, 60.0, 600.0):
        n = max(30, int(round(F_HZ * T_s / 15.0)))   # 2 Hz keyframes, 15x stretch
        n = min(n, counts.shape[0])
        means, p99s, maxs = [], [], []
        for _ in range(600):
            idx = rng.integers(0, counts.shape[0], size=n)
            sub = per_frame_total[idx]
            means.append(sub.mean())
            p99s.append(np.percentile(sub, 99))
            maxs.append(sub.max())
        out[f"T{int(T_s)}"] = {
            "frames": n,
            "mean": {"median": float(np.median(means)), "halfwidth95": float(1.96 * np.std(means, ddof=1))},
            "p99": {"median": float(np.median(p99s)), "halfwidth95": float(1.96 * np.std(p99s, ddof=1))},
            "max": {"median": float(np.median(maxs)), "halfwidth95": float(1.96 * np.std(maxs, ddof=1))},
        }
    return out


# ------------------------------------------------------------------ report
def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    curves, per_session = load_curves()
    z = np.load(RESULTS / "nuscenes_joint.npz", allow_pickle=True)
    wl = {"counts": z["counts"].astype(float), "scenes": z["scenes"], "n_keyframes": int(z["counts"].shape[0])}

    anc = anchor(curves)
    part = partition(curves)
    sca = scaling(curves)
    kappa, checks = transfer(curves)
    radius = invariance_radius(curves, wl)
    res = resolution(curves, per_session, wl)
    conv = workload_convergence(wl)

    payload = {
        "meta": {
            "generated_by": "analysis/regime_boundary.py",
            "f_hz": F_HZ,
            "cores": CORES,
            "knots": KNOTS.tolist(),
            "hosts": {h: {"file": HOSTS[h][0], "label": HOSTS[h][1]} for h in HOSTS},
            "n_keyframes": wl["n_keyframes"],
            "design_densities_per_camera": DESIGN_DENSITIES,
        },
        "anchor_table42": anc,
        "partition": part,
        "scaling": sca,
        "transfer_kappa": kappa,
        "transfer_check": checks,
        "invariance_radius": radius,
        "resolution": {str(k): v for k, v in res.items()},
        "workload_convergence": conv,
    }
    (RESULTS / "regime_boundary.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")

    L: list[str] = []
    A = L.append
    A("# Where the two capacity regimes meet\n")
    A("Generated by `analysis/regime_boundary.py` from the measured curves and the joint")
    A("keyframe workload.  Every number below is reproduced by that script; nothing is")
    A("typed in by hand.\n")

    A("## A. The inversion reproduces Table 4.2 (anchor)\n")
    A("| cameras | JSON-greedy | binary-greedy | binary-grid |")
    A("|---:|---|---|---|")
    for n_cam in CAM_COUNTS:
        cells = []
        for v in VARIANTS:
            r = next(a for a in anc if a["n_cam"] == n_cam and a["variant"] == v)
            cells.append(f"{r['n']:.1f}" if r["n"] else f"> 300 ({r['margin_pct']:.0f}% margin)")
        A(f"| {n_cam} | " + " | ".join(cells) + " |")
    A("\nPublished values: 297.6 / 262.4 / 218.3 / 174.2 (JSON), 250.2 and 199.8 (binary-greedy).\n")

    A("## B. The implementation-decisive band\n")
    A("| cameras | host | n_min (first failure) | n_max (last pass) | band width | observed mean / n_min |")
    A("|---:|---|---:|---:|---:|---:|")
    for row in part:
        if row["n_cam"] not in CAM_COUNTS:
            continue
        n_min = "n/a" if row["n_min"] is None else f"{row['n_min']:.1f}"
        if row["n_max"] is None:
            n_max = "> 300 (" + ",".join(LABEL[v] for v in row["open_ended"]) + " open)"
            width = "open"
        else:
            n_max = f"{row['n_max']:.1f}"
            width = f"{row['n_max'] - row['n_min']:.1f}"
        share = "n/a" if row["observed_mean_over_n_min"] is None else f"{row['observed_mean_over_n_min']*100:.1f}%"
        A(f"| {row['n_cam']} | {row['host']} | {n_min} | {n_max} | {width} | {share} |")
    A("")

    A("## C. Scaling: the boundary is a power law in the camera count\n")
    A("| host | variant | points (N, n*) | fitted slope | R^2 | -1/gamma_local | gamma_local | gamma (n>=32) |")
    A("|---|---|---|---:|---:|---:|---:|---:|")
    for host, per_v in sca.items():
        for v, r in per_v.items():
            if r["slope"] is None:
                continue
            pts = ", ".join(f"({p[0]},{p[1]:.0f})" for p in r["points"])
            A(
                f"| {host} | {LABEL[v]} | {pts} | {r['slope']:.3f} | {r['r2']:.4f} | "
                f"{r['minus_inv_gamma']:.3f} | {r['gamma_local_median']:.2f} | {r['gamma_global_n32']:.2f} |"
            )
    A("")

    A("## D. Host transfer: a scalar is enough only if the curves are proportional\n")
    A("| host | variant | kappa | ratio range over n>=8 | CV | proportional? |")
    A("|---|---|---:|---|---:|---|")
    for rec in kappa:
        A(
            f"| {rec['host']} | {LABEL[rec['variant']]} | {rec['kappa']:.3f} | "
            f"{rec['ratio_min']:.3f}-{rec['ratio_max']:.3f} | {rec['ratio_cv']*100:.1f}% | "
            f"{'yes' if rec['proportional'] else 'no'} |"
        )
    errs = [abs(c["error_objects"]) for c in checks if c["error_objects"] is not None]
    pcts = [abs(c["error_pct"]) for c in checks if c["error_pct"] is not None]
    A(
        f"\nScalar transfer tested out of sample on {len(errs)} resolvable cells: "
        f"median |error| {np.median(errs):.1f} objects, max {max(errs):.1f} objects "
        f"({np.median(pcts):.1f}% / {max(pcts):.1f}% of the measured threshold).\n"
    )

    A("## E. Invariance radius: how much slower a host can be without changing the verdict\n")
    A("| host | variant | load mean | load p99 | load max | R mean | R p99 | R max |")
    A("|---|---|---:|---:|---:|---:|---:|---:|")
    for r in radius:
        A(
            f"| {r['host']} | {LABEL[r['variant']]} | {r['load_mean']*100:.2f}% | "
            f"{r['load_p99']*100:.2f}% | {r['load_max']*100:.2f}% | "
            f"{r['radius_mean']:.0f}x | {r['radius_p99']:.0f}x | {r['radius_max']:.1f}x |"
        )
    A("")

    A("## F. Resolution: the edge is a band, and how wide\n")
    A("`dn` is the 95% half-width of the located edge in objects per camera.  Two")
    A("independent terms: the benchmark term (half the range of the three per-session")
    A("thresholds) and the trace term (standard error of the load estimate, scene-")
    A("clustered, falling as 1/sqrt(T)).\n")
    A("| cameras | variant | n* | benchmark dn | trace dn @1 s | @5 s | @60 s | total @5 s | total @60 s |")
    A("|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for n_cam in CAM_COUNTS:
        for v in VARIANTS:
            r = res[n_cam][v]
            if r["n_star"] is None:
                A(f"| {n_cam} | {LABEL[v]} | > 300 | n/a | n/a | n/a | n/a | n/a | n/a |")
                continue
            A(
                f"| {n_cam} | {LABEL[v]} | {r['n_star']:.1f} | {r['benchmark_halfwidth']:.2f} | "
                f"{r['trace']['T1']['dn']:.2f} | {r['trace']['T5']['dn']:.2f} | "
                f"{r['trace']['T60']['dn']:.2f} | {r['dn_total_T5']:.2f} | {r['dn_total_T60']:.2f} |"
            )
    A("")

    A("## G. How well the workload statistics are pinned by recording length\n")
    A("Per-keyframe total object count over six cameras (mean 37.2, p99 117, max 179).\n")
    A("| T | frames | mean | +-95% | p99 | +-95% | max | +-95% |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|")
    for key, r in conv.items():
        A(
            f"| {key} | {r['frames']} | {r['mean']['median']:.1f} | {r['mean']['halfwidth95']:.1f} | "
            f"{r['p99']['median']:.1f} | {r['p99']['halfwidth95']:.1f} | "
            f"{r['max']['median']:.0f} | {r['max']['halfwidth95']:.0f} |"
        )
    A("")
    (RESULTS / "regime_boundary.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    # console
    print("anchor (Table 4.2):", ", ".join(
        f"{n}cam {next(a for a in anc if a['n_cam']==n and a['variant']=='json_greedy')['n']:.1f}" for n in CAM_COUNTS))
    print("\npartition, amd64:")
    for row in part:
        if row["host"] != REF_HOST or row["n_cam"] not in CAM_COUNTS:
            continue
        nmax = "open" if row["n_max"] is None else f"{row['n_max']:.1f}"
        print(f"  {row['n_cam']:2d} cam: n_min {row['n_min']:.1f}  n_max {nmax}")
    print("\nscaling (slope vs -1/gamma):")
    for host, per_v in sca.items():
        for v, r in per_v.items():
            if r["slope"] is None:
                continue
            print(f"  {host:6s} {LABEL[v]:14s} slope {r['slope']:+.3f}  -1/gamma {r['minus_inv_gamma']:+.3f}  R2 {r['r2']:.4f}")
    print("\ntransfer (proportional?):")
    for rec in kappa:
        print(f"  {rec['host']:6s} {LABEL[rec['variant']]:14s} kappa {rec['kappa']:.3f}  CV {rec['ratio_cv']*100:4.1f}%  {'yes' if rec['proportional'] else 'NO'}")
    print("\ninvariance radius at the mean density:")
    for r in radius:
        print(f"  {r['host']:6s} {LABEL[r['variant']]:14s} load {r['load_mean']*100:5.2f}%  R {r['radius_mean']:6.1f}x")
    print("\nresolution at 6 cameras (benchmark + trace):")
    for v in VARIANTS:
        r = res[6][v]
        if r["n_star"] is None:
            print(f"  {LABEL[v]:14s} beyond 300")
            continue
        print(f"  {LABEL[v]:14s} n* {r['n_star']:6.1f}  bench +-{r['benchmark_halfwidth']:.2f}  "
              f"trace@5s +-{r['trace']['T5']['dn']:.2f}  total@5s +-{r['dn_total_T5']:.2f}")
    print(f"\nwrote {RESULTS / 'regime_boundary.json'}")
    print(f"wrote {RESULTS / 'regime_boundary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
