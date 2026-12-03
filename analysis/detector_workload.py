#!/usr/bin/env python3
"""detector_workload.py -- replace the geometric proxy with real detector output.

The manuscript's observed-density workload is a *geometric proxy*: annotated 3D
boxes projected into each camera plane, counted if the centre falls inside the
image.  It is not a detector's output, and the paper states that the sign of the
resulting bias is unknown.

This script measures that gap and produces a detector-derived workload:

  1. runs the VisDrone-trained YOLO26n checkpoint of the parent project (the same
     detector as the follow-on study [18]) over the 548-image VisDrone val split,
     once, at a low confidence floor, keeping every box with its score;
  2. reports the number of boxes above each operating threshold (0.10, 0.25,
     0.50) per image, and compares it with the annotation count of the *same*
     image -- a paired comparison, so the bias is signed, not assumed;
  3. evaluates the measured receiver curves on the detector-derived counts and
     reports the resulting per-camera load and camera capacity at 30 Hz.

Nothing is trained, tuned or selected here.  The checkpoint, the split and the
confidence thresholds are fixed before the run; the only choice is the primary
threshold, 0.25, which is stated with the other two as sensitivity.

Reads (read-only, parent project):
    runs/train/r1_yolo26n_visdrone_640__s43/weights/best.pt
    data/processed/visdrone/images/val, data/processed/visdrone/labels/val
Writes:
    results/detector_counts.json
    results/detector_workload.md

Run:  python analysis/detector_workload.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = ROOT / "results"
PARENT = Path(r"D:\Deepseek Harness\yolo\yolo26-detection")
WEIGHTS = PARENT / "runs" / "train" / "r1_yolo26n_visdrone_640__s43" / "weights" / "best.pt"
IMG_DIR = PARENT / "data" / "processed" / "visdrone" / "images" / "val"
LBL_DIR = PARENT / "data" / "processed" / "visdrone" / "labels" / "val"

CONF_FLOOR = 0.01           # keep every box above this, threshold offline
DEVICE = "cpu"              # the 8 GB laptop GPU OOMs on batched inference; this
                            # run is CPU-bound and takes a few minutes
THRESHOLDS = (0.10, 0.25, 0.50)
PRIMARY = 0.25
IMGSZ = 640
F_HZ = 30.0
CORES = 1.0

sys.path.insert(0, str(HERE))
from regime_boundary import HOSTS, LABEL, VARIANTS, load_curves, service_at, invert  # noqa: E402


def annotation_counts() -> dict[str, int]:
    return {
        p.stem: sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip())
        for p in sorted(LBL_DIR.glob("*.txt"))
    }


def _environment() -> dict:
    import platform

    try:
        import torch
        import ultralytics

        return {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "ultralytics": ultralytics.__version__,
            "cuda_available": bool(torch.cuda.is_available()),
        }
    except Exception:  # pragma: no cover - diagnostics only
        return {"python": platform.python_version()}


def run_detector() -> list[dict]:
    os.environ.setdefault("YOLO_CONFIG_DIR", str(Path(os.environ.get("TEMP", ".")) / "ultralytics_cfg"))
    from ultralytics import YOLO

    model = YOLO(str(WEIGHTS))
    images = sorted(IMG_DIR.glob("*.jpg"))
    records = []
    for i, p in enumerate(images):
        res = model.predict(
            source=str(p),
            imgsz=IMGSZ,
            conf=CONF_FLOOR,
            iou=0.7,
            max_det=1000,
            device=DEVICE,
            verbose=False,
            save=False,
        )[0]
        name = Path(res.path).name
        scores = res.boxes.conf.detach().cpu().numpy().astype(float) if res.boxes is not None else np.array([])
        cls = res.boxes.cls.detach().cpu().numpy().astype(int) if res.boxes is not None else np.array([])
        records.append(
            {
                "name": name,
                "n_at_floor": int(scores.size),
                "n": {f"{t:.2f}": int((scores >= t).sum()) for t in THRESHOLDS},
                "classes": {int(c): int((cls == c).sum()) for c in np.unique(cls)} if scores.size else {},
            }
        )
        if (i + 1) % 100 == 0:
            print(f"  {i + 1}/{len(images)}", flush=True)
    return records


def summarise(records: list[dict], ann: dict[str, int]) -> dict:
    out = {"thresholds": {}, "paired": {}}
    names = [r["name"] for r in records]
    ann_counts = np.array([ann.get(Path(n).stem, 0) for n in names], float)

    for t in THRESHOLDS:
        key = f"{t:.2f}"
        det = np.array([r["n"][key] for r in records], float)
        out["thresholds"][key] = {
            "mean": float(det.mean()),
            "median": float(np.median(det)),
            "p90": float(np.percentile(det, 90)),
            "p99": float(np.percentile(det, 99)),
            "max": float(det.max()),
            "empty_fraction": float((det == 0).mean()),
        }
        if abs(t - PRIMARY) < 1e-9:
            ratio = det / np.maximum(ann_counts, 1)
            from scipy.stats import wilcoxon

            stat, pval = wilcoxon(det, ann_counts)
            out["paired"] = {
                "n_images": int(len(det)),
                "annotation": {
                    "mean": float(ann_counts.mean()),
                    "median": float(np.median(ann_counts)),
                    "p99": float(np.percentile(ann_counts, 99)),
                    "max": float(ann_counts.max()),
                },
                "detector": {
                    "mean": float(det.mean()),
                    "median": float(np.median(det)),
                    "p99": float(np.percentile(det, 99)),
                    "max": float(det.max()),
                },
                "mean_bias_det_minus_ann": float(det.mean() - ann_counts.mean()),
                "mean_bias_pct": float(100.0 * (det.mean() - ann_counts.mean()) / ann_counts.mean()),
                "median_ratio_det_over_ann": float(np.median(ratio)),
                "iqr_ratio": [float(np.percentile(ratio, 25)), float(np.percentile(ratio, 75))],
                "fraction_images_detector_below_annotation": float((det < ann_counts).mean()),
                "fraction_images_detector_above_annotation": float((det > ann_counts).mean()),
                "wilcoxon_stat": float(stat),
                "wilcoxon_p": float(pval),
            }
    return out


def capacity(summary: dict) -> dict:
    """Measured receiver cost at the detector densities -> load and capacity."""
    curves, _per_session = load_curves()
    out = {}
    for host in ("amd64", "rdk"):
        out[host] = {}
        for v in VARIANTS:
            s_knots = curves[host][v]
            row = {}
            for stat in ("mean", "p99", "max"):
                n = summary["thresholds"][f"{PRIMARY:.2f}"][stat]
                s_us = float(service_at(n, s_knots))
                load = F_HZ * CORES * s_us / 1e6
                row[stat] = {
                    "n": n,
                    "service_us": s_us,
                    "load_one_camera": load,
                    "max_cameras_at_30hz": float(CORES / load),
                }
            # six-camera i.i.d. construction, stated as a construction
            n_mean = summary["thresholds"][f"{PRIMARY:.2f}"]["mean"]
            s_us = float(service_at(n_mean, s_knots))
            row["six_camera_mean_iid"] = {
                "load": 6.0 * F_HZ * s_us / 1e6,
                "feasible": bool(6.0 * F_HZ * s_us / 1e6 <= 1.0),
            }
            out[host][v] = row
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for p in (WEIGHTS, IMG_DIR, LBL_DIR):
        if not p.exists():
            print(f"missing input: {p}")
            return 2
    ann = annotation_counts()
    print(f"weights {WEIGHTS.name}, {len(ann)} labelled val images")
    cache = RESULTS / "detector_records.json"
    if cache.exists() and "--force" not in sys.argv:
        records = json.loads(cache.read_text(encoding="utf-8"))
        print(f"reusing {len(records)} cached records from {cache.name} (pass --force to re-run)")
    else:
        print("running the detector once at the confidence floor ...")
        records = run_detector()
        cache.write_text(json.dumps(records, indent=1), encoding="utf-8")
    summary = summarise(records, ann)
    cap = capacity(summary)

    payload = {
        "meta": {
            "generated_by": "analysis/detector_workload.py",
            "weights": str(WEIGHTS),
            "images": str(IMG_DIR),
            "n_images": len(records),
            "imgsz": IMGSZ,
            "conf_floor": CONF_FLOOR,
            "thresholds": list(THRESHOLDS),
            "primary_threshold": PRIMARY,
            "iou": 0.7,
            "max_det": 1000,
            "device": DEVICE,
            "f_hz": F_HZ,
            "environment": _environment(),
        },
        "summary": summary,
        "capacity": cap,
        "per_image": records,
    }
    (RESULTS / "detector_counts.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")

    s = summary["thresholds"][f"{PRIMARY:.2f}"]
    p = summary["paired"]
    L = []
    L.append("# Detector-derived workload (VisDrone val, YOLO26n checkpoint)\n")
    L.append("Generated by `analysis/detector_workload.py`.  One inference pass at a 0.01")
    L.append("confidence floor; every threshold below is applied offline to the same run.\n")
    L.append("| threshold | mean | median | p90 | p99 | max | empty frames |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for t in THRESHOLDS:
        r = summary["thresholds"][f"{t:.2f}"]
        L.append(
            f"| {t:.2f} | {r['mean']:.2f} | {r['median']:.0f} | {r['p90']:.0f} | "
            f"{r['p99']:.0f} | {r['max']:.0f} | {r['empty_fraction']*100:.1f}% |"
        )
    L.append("")
    L.append("## Paired comparison with the annotation count of the same image (tau = 0.25)\n")
    L.append(f"- images: {p['n_images']}")
    L.append(f"- annotations: mean {p['annotation']['mean']:.2f}, median {p['annotation']['median']:.0f}, "
             f"p99 {p['annotation']['p99']:.0f}, max {p['annotation']['max']:.0f}")
    L.append(f"- detector:    mean {p['detector']['mean']:.2f}, median {p['detector']['median']:.0f}, "
             f"p99 {p['detector']['p99']:.0f}, max {p['detector']['max']:.0f}")
    L.append(f"- mean bias (detector - annotation): {p['mean_bias_det_minus_ann']:+.2f} "
             f"({p['mean_bias_pct']:+.1f}%)")
    L.append(f"- median per-image ratio: {p['median_ratio_det_over_ann']:.3f} "
             f"(IQR {p['iqr_ratio'][0]:.3f}-{p['iqr_ratio'][1]:.3f})")
    L.append(f"- images with detector below annotation: {p['fraction_images_detector_below_annotation']*100:.1f}%")
    L.append(f"- images with detector above annotation: {p['fraction_images_detector_above_annotation']*100:.1f}%")
    L.append(f"- Wilcoxon signed-rank: W = {p['wilcoxon_stat']:.0f}, p = {p['wilcoxon_p']:.3g}")
    L.append("")
    L.append("## Measured receiver capacity at the detector density (per camera, 30 Hz, one core)\n")
    L.append("| host | variant | load @ mean | max cameras @ mean | load @ p99 | max cameras @ p99 |")
    L.append("|---|---|---:|---:|---:|---:|")
    for host, per_v in cap.items():
        for v, row in per_v.items():
            L.append(
                f"| {host} | {LABEL[v]} | {row['mean']['load_one_camera']*100:.2f}% | "
                f"{row['mean']['max_cameras_at_30hz']:.1f} | "
                f"{row['p99']['load_one_camera']*100:.2f}% | {row['p99']['max_cameras_at_30hz']:.1f} |"
            )
    L.append("")
    (RESULTS / "detector_workload.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    print(f"\nthreshold {PRIMARY}: mean {s['mean']:.2f}, p99 {s['p99']:.0f}, max {s['max']:.0f} boxes/frame")
    print(f"paired: detector mean {p['detector']['mean']:.2f} vs annotation {p['annotation']['mean']:.2f} "
          f"({p['mean_bias_pct']:+.1f}%), p = {p['wilcoxon_p']:.3g}")
    for v in VARIANTS:
        r = cap["amd64"][v]
        print(f"  amd64 {LABEL[v]:14s} load@mean {r['mean']['load_one_camera']*100:5.2f}%  "
              f"max cams {r['mean']['max_cameras_at_30hz']:5.1f}  load@p99 {r['p99']['load_one_camera']*100:6.2f}%")
    print(f"wrote {RESULTS / 'detector_counts.json'}")
    print(f"wrote {RESULTS / 'detector_workload.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
