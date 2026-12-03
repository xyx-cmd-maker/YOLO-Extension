#!/usr/bin/env python3
"""nuscenes_mini_detector.py -- measured six-camera workload on the real rig.

The observed-density rows of the manuscript are a geometric proxy: annotated 3D
boxes projected into the six nuScenes camera planes at keyframes.  This script
replaces that proxy on a subset of the same rig by running a *detector* on the
actual camera images, so that the joint per-keyframe object count is measured
end to end rather than projected.

Scope of what it can and cannot say
-----------------------------------
* It runs a COCO-pretrained YOLO26n, whose class set is not the 23 annotated
  nuScenes categories, so the detector count and the projection count are not a
  like-for-like comparison of the same object set.  The paired comparison is
  reported as a *density* comparison, and the class mismatch is stated.
* It covers the nuScenes v1.0-mini split (10 scenes, 404 keyframes, 2,424
  camera frames), a 1.2% sample of the 34,149 keyframes used for the full trace.
  The point of the run is that the number is measured on the rig, not projected.

Reads
    G:\\yolo26-extension\\data\\nuscenes\\v1.0-mini\\*.json
    G:\\yolo26-extension\\data\\nuscenes\\samples\\CAM_*\\*.jpg
    G:\\yolo26-extension\\weights\\yolo26n.pt
    results/microbench_v2.json, rdk_s100p_microbench_v2.json   (through regime_boundary)
Writes
    results/nuscenes_mini_detector.json
    results/nuscenes_mini_detector.md

Run:  python analysis/nuscenes_mini_detector.py [--limit N] [--force]
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = ROOT / "results"
DATA = Path(r"G:\yolo26-extension\data\nuscenes\v1.0-mini")
IMG_ROOT = Path(r"G:\yolo26-extension\data\nuscenes")
WEIGHTS = Path(r"G:\yolo26-extension\weights\yolo26n.pt")

CONF_FLOOR = 0.01
THRESHOLDS = (0.10, 0.25, 0.50)
PRIMARY = 0.25
IMGSZ = 640
DEVICE = "cpu"

sys.path.insert(0, str(HERE))
from nuscenes_trace import CAM_CHANNELS, quat_to_R, stream_array  # noqa: E402
from regime_boundary import F_HZ, VARIANTS, load_curves, service_at  # noqa: E402


def projected_counts() -> list[dict]:
    """Per (sample, channel) projected annotation count, exactly as Sec. 3.5 does it."""
    sensor_channel = {}
    for s in stream_array(str(DATA / "sensor.json")):
        sensor_channel[s["token"]] = s["channel"]

    cs = {}
    for c in stream_array(str(DATA / "calibrated_sensor.json")):
        R = quat_to_R(c["rotation"]).T
        cs[c["token"]] = {
            "K": np.array(c["camera_intrinsic"], dtype=np.float64) if c["camera_intrinsic"] else None,
            "R": R,
            "t": -R @ np.array(c["translation"], dtype=np.float64),
            "channel": sensor_channel.get(c["sensor_token"], ""),
        }

    frames: dict[str, list] = defaultdict(list)
    need_ego = set()
    for sd in stream_array(str(DATA / "sample_data.json")):
        if not sd["is_key_frame"]:
            continue
        c = cs[sd["calibrated_sensor_token"]]
        if c["channel"] not in CAM_CHANNELS:
            continue
        frames[sd["sample_token"]].append(
            (c["channel"], sd["calibrated_sensor_token"], sd["ego_pose_token"],
             sd["width"], sd["height"], sd["filename"])
        )
        need_ego.add(sd["ego_pose_token"])

    ego = {}
    for ep in stream_array(str(DATA / "ego_pose.json")):
        if ep["token"] in need_ego:
            R = quat_to_R(ep["rotation"])
            ego[ep["token"]] = (R.T, -R.T @ np.array(ep["translation"], dtype=np.float64))
            if len(ego) == len(need_ego):
                break

    ann: dict[str, list] = defaultdict(list)
    for a in stream_array(str(DATA / "sample_annotation.json")):
        if a["sample_token"] in frames:
            ann[a["sample_token"]].append(a["translation"])

    rows = []
    for stok, cams in frames.items():
        pts = np.asarray(ann.get(stok, []), dtype=np.float64)
        for (ch, cs_tok, ego_tok, W, H, fname) in cams:
            if pts.size == 0:
                rows.append({"sample": stok, "channel": ch, "filename": fname, "projected": 0})
                continue
            Re, te = ego[ego_tok]
            p_cam = (pts @ Re.T + te) @ cs[cs_tok]["R"].T + cs[cs_tok]["t"]
            z = p_cam[:, 2]
            ok = z > 1e-3
            if not ok.any():
                rows.append({"sample": stok, "channel": ch, "filename": fname, "projected": 0})
                continue
            K = cs[cs_tok]["K"]
            u = K[0, 0] * p_cam[:, 0] / z + K[0, 2]
            v = K[1, 1] * p_cam[:, 1] / z + K[1, 2]
            inside = ok & (u >= 0) & (u < W) & (v >= 0) & (v < H)
            rows.append({"sample": stok, "channel": ch, "filename": fname,
                         "projected": int(inside.sum())})
    return rows


def image_path(fname: str) -> Path:
    """nuScenes filenames are relative to the version root; accept either root."""
    for root in (DATA, IMG_ROOT):
        p = root / fname
        if p.exists():
            return p
    return IMG_ROOT / fname


def run_detector(rows: list[dict]) -> list[dict]:
    os.environ.setdefault("YOLO_CONFIG_DIR", str(Path(os.environ.get("TEMP", ".")) / "ultralytics_cfg"))
    from ultralytics import YOLO

    model = YOLO(str(WEIGHTS))
    for i, r in enumerate(rows):
        p = image_path(r["filename"])
        res = model.predict(source=str(p), imgsz=IMGSZ, conf=CONF_FLOOR, iou=0.7,
                            max_det=1000, device=DEVICE, verbose=False, save=False)[0]
        scores = (res.boxes.conf.detach().cpu().numpy().astype(float)
                  if res.boxes is not None else np.array([]))
        r["detector"] = {f"{t:.2f}": int((scores >= t).sum()) for t in THRESHOLDS}
        r["n_at_floor"] = int(scores.size)
        if (i + 1) % 200 == 0:
            print(f"  {i + 1}/{len(rows)}", flush=True)
    return rows


def summarise(rows: list[dict]) -> dict:
    key = f"{PRIMARY:.2f}"
    proj = np.array([r["projected"] for r in rows], float)
    det = np.array([r["detector"][key] for r in rows], float)

    from scipy.stats import wilcoxon

    ratio = det / np.maximum(proj, 1)
    stat, pval = wilcoxon(det, proj)

    samples: dict[str, dict] = defaultdict(lambda: {"projected": 0, "detector": 0, "n_cam": 0})
    for r in rows:
        s = samples[r["sample"]]
        s["projected"] += r["projected"]
        s["detector"] += r["detector"][key]
        s["n_cam"] += 1
    joint_proj = np.array([s["projected"] for s in samples.values()], float)
    joint_det = np.array([s["detector"] for s in samples.values()], float)

    curves, _ = load_curves()

    return {
        "n_camera_frames": int(len(rows)),
        "n_keyframes": int(len(samples)),
        "n_cameras_per_keyframe": sorted({s["n_cam"] for s in samples.values()}),
        "paired": {
            "projected": {"mean": float(proj.mean()), "median": float(np.median(proj)),
                          "p99": float(np.percentile(proj, 99)), "max": float(proj.max())},
            "detector": {"mean": float(det.mean()), "median": float(np.median(det)),
                         "p99": float(np.percentile(det, 99)), "max": float(det.max())},
            "mean_bias_pct": float(100.0 * (det.mean() - proj.mean()) / proj.mean()),
            "median_ratio": float(np.median(ratio)),
            "iqr_ratio": [float(np.percentile(ratio, 25)), float(np.percentile(ratio, 75))],
            "fraction_below": float((det < proj).mean()),
            "wilcoxon_p": float(pval),
        },
        "joint": {
            "projected": {"mean": float(joint_proj.mean()), "median": float(np.median(joint_proj)),
                          "p99": float(np.percentile(joint_proj, 99)), "max": float(joint_proj.max())},
            "detector": {"mean": float(joint_det.mean()), "median": float(np.median(joint_det)),
                         "p99": float(np.percentile(joint_det, 99)), "max": float(joint_det.max())},
        },
    }


def load_rows(rows: list[dict], curves) -> dict:
    """Joint six-camera receiver load per keyframe, both counts, both hosts."""
    key = f"{PRIMARY:.2f}"
    by_sample: dict[str, list] = defaultdict(list)
    for r in rows:
        by_sample[r["sample"]].append(r)
    out = {}
    for host in ("amd64", "rdk"):
        for v in VARIANTS:
            s = curves[host][v]
            lp = [float(service_at(np.array([r["projected"] for r in rs], float), s).sum())
                  for rs in by_sample.values()]
            ld = [float(service_at(np.array([r["detector"][key] for r in rs], float), s).sum())
                  for rs in by_sample.values()]
            lp = np.array(lp) * F_HZ / 1e6
            ld = np.array(ld) * F_HZ / 1e6
            out[f"{host}|{v}"] = {
                "projected": {"mean": float(lp.mean()), "p99": float(np.percentile(lp, 99)),
                              "max": float(lp.max())},
                "detector": {"mean": float(ld.mean()), "p99": float(np.percentile(ld, 99)),
                             "max": float(ld.max())},
            }
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    for p in (DATA / "sample_data.json", WEIGHTS):
        if not p.exists():
            print(f"missing input: {p}")
            return 2

    cache = RESULTS / "nuscenes_mini_records.json"
    if cache.exists() and "--force" not in sys.argv and limit is None:
        rows = json.loads(cache.read_text(encoding="utf-8"))
        print(f"reusing {len(rows)} cached records (pass --force to re-run)")
    else:
        print("projecting annotations into the mini keyframes ...")
        rows = projected_counts()
        if limit:
            keep = sorted({r["sample"] for r in rows})[:limit]
            rows = [r for r in rows if r["sample"] in keep]
        print(f"{len(rows)} camera frames, {len({r['sample'] for r in rows})} keyframes; "
              f"running the detector on {DEVICE} ...")
        rows = run_detector(rows)
        if limit is None:
            cache.write_text(json.dumps(rows, indent=1), encoding="utf-8")

    curves, _ = load_curves()
    summary = summarise(rows)
    summary["load"] = load_rows(rows, curves)
    summary["meta"] = {
        "generated_by": "analysis/nuscenes_mini_detector.py",
        "data": str(DATA),
        "weights": str(WEIGHTS),
        "weights_classes": "COCO 80",
        "imgsz": IMGSZ,
        "conf_floor": CONF_FLOOR,
        "primary_threshold": PRIMARY,
        "device": DEVICE,
        "load_convention": "joint six-camera keyframe, load = f * sum_k S(n_k) / 1e6",
    }
    (RESULTS / "nuscenes_mini_detector.json").write_text(
        json.dumps(summary, indent=1), encoding="utf-8")

    p, j = summary["paired"], summary["joint"]
    L = ["# Measured six-camera workload on the nuScenes mini rig\n",
         "Generated by `analysis/nuscenes_mini_detector.py`: a COCO-pretrained YOLO26n",
         "run over the actual camera images of the nuScenes v1.0-mini keyframes, paired",
         "with the geometric projection of Sec. 3.5 on the same frames.\n",
         f"- camera frames: {summary['n_camera_frames']}, keyframes: {summary['n_keyframes']}",
         f"- per (frame, camera), projected: mean {p['projected']['mean']:.2f}, "
         f"p99 {p['projected']['p99']:.0f}, max {p['projected']['max']:.0f}",
         f"- per (frame, camera), detector: mean {p['detector']['mean']:.2f}, "
         f"p99 {p['detector']['p99']:.0f}, max {p['detector']['max']:.0f}",
         f"- mean bias {p['mean_bias_pct']:+.1f}%, median ratio {p['median_ratio']:.3f} "
         f"(IQR {p['iqr_ratio'][0]:.3f}-{p['iqr_ratio'][1]:.3f}), "
         f"below in {p['fraction_below']*100:.1f}%, Wilcoxon p = {p['wilcoxon_p']:.2e}",
         f"- joint per keyframe, projected: mean {j['projected']['mean']:.1f}, "
         f"p99 {j['projected']['p99']:.0f}, max {j['projected']['max']:.0f}",
         f"- joint per keyframe, detector: mean {j['detector']['mean']:.1f}, "
         f"p99 {j['detector']['p99']:.0f}, max {j['detector']['max']:.0f}",
         "",
         "## Joint six-camera receiver load (fraction of one core)\n",
         "| host | variant | projected mean | projected max | detector mean | detector max |",
         "|---|---|---:|---:|---:|---:|"]
    for k, d in summary["load"].items():
        host, v = k.split("|")
        L.append(f"| {host} | {v} | {d['projected']['mean']*100:.2f}% | "
                 f"{d['projected']['max']*100:.2f}% | {d['detector']['mean']*100:.2f}% | "
                 f"{d['detector']['max']*100:.2f}% |")
    L.append("")
    (RESULTS / "nuscenes_mini_detector.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
