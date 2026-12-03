#!/usr/bin/env python3
"""nuscenes_class_gap.py -- how far the detector's class set explains its count.

The mini-rig run of `nuscenes_mini_detector.py` pairs a COCO detector's count with
the projection of *all* annotated instances, so the two count different object
sets.  This script bounds that gap three ways, all from data already on disk:

  1. splits the projected annotations into the six COCO-mappable categories and
     the rest, so the detector can be compared with a like-class subset;
  2. forms a **class-corrected** density = detector count + projected non-COCO
     instances, i.e. what a 23-class detector would emit if it detected the
     remaining classes as well as the COCO ones (an assumption, stated);
  3. repeats the comparison at three operating thresholds and gives a
     scene-clustered bootstrap interval on the paired ratio, so the transport of
     the ratio to the full trace has an uncertainty rather than a point value.

Reads
    G:\\yolo26-extension\\data\\nuscenes\\v1.0-mini\\*.json
    results/nuscenes_mini_records.json
    results/microbench_v2.json, rdk_s100p_microbench_v2.json  (through regime_boundary)
Writes
    results/nuscenes_class_gap.json
    results/nuscenes_class_gap.md

Run:  python analysis/nuscenes_class_gap.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = ROOT / "results"
DATA = Path(r"G:\yolo26-extension\data\nuscenes\v1.0-mini")

sys.path.insert(0, str(HERE))
from nuscenes_trace import CAM_CHANNELS, quat_to_R, stream_array  # noqa: E402
from regime_boundary import F_HZ, VARIANTS, load_curves, service_at  # noqa: E402

THRESHOLDS = ("0.10", "0.25", "0.50")
PRIMARY = "0.25"

# nuScenes category -> COCO class (only these six are mappable)
COCO_MAP = {
    "vehicle.car": "car",
    "vehicle.truck": "truck",
    "vehicle.bus.bendy": "bus",
    "vehicle.bus.rigid": "bus",
    "vehicle.bicycle": "bicycle",
    "vehicle.motorcycle": "motorcycle",
}


def is_coco(name: str) -> bool:
    return name in COCO_MAP or name.startswith("human.pedestrian.")


def projections() -> list[dict]:
    """Per (sample, channel): projected counts split by class group."""
    sensor_channel = {}
    for s in stream_array(str(DATA / "sensor.json")):
        sensor_channel[s["token"]] = s["channel"]
    cat = {c["token"]: c["name"] for c in stream_array(str(DATA / "category.json"))}

    cs = {}
    for c in stream_array(str(DATA / "calibrated_sensor.json")):
        R = quat_to_R(c["rotation"]).T
        cs[c["token"]] = {"K": np.array(c["camera_intrinsic"], dtype=np.float64),
                          "R": R, "t": -R @ np.array(c["translation"], dtype=np.float64),
                          "channel": sensor_channel.get(c["sensor_token"], "")}

    frames: dict[str, list] = defaultdict(list)
    need_ego = set()
    for sd in stream_array(str(DATA / "sample_data.json")):
        if not sd["is_key_frame"]:
            continue
        c = cs[sd["calibrated_sensor_token"]]
        if c["channel"] not in CAM_CHANNELS:
            continue
        frames[sd["sample_token"]].append(
            (c["channel"], sd["calibrated_sensor_token"], sd["ego_pose_token"], sd["width"], sd["height"]))
        need_ego.add(sd["ego_pose_token"])

    ego = {}
    for ep in stream_array(str(DATA / "ego_pose.json")):
        if ep["token"] in need_ego:
            R = quat_to_R(ep["rotation"])
            ego[ep["token"]] = (R.T, -R.T @ np.array(ep["translation"], dtype=np.float64))
            if len(ego) == len(need_ego):
                break

    ann: dict[str, list] = defaultdict(list)
    inst_cat = {i["token"]: i["category_token"] for i in stream_array(str(DATA / "instance.json"))}
    for a in stream_array(str(DATA / "sample_annotation.json")):
        if a["sample_token"] in frames:
            name = cat.get(inst_cat.get(a["instance_token"], ""), "")
            ann[a["sample_token"]].append((a["translation"], name))

    rows = []
    for stok, cams in frames.items():
        for (ch, cs_tok, ego_tok, W, H) in cams:
            pts = ann.get(stok, [])
            rec = {"sample": stok, "channel": ch, "proj_coco": 0, "proj_non": 0}
            if pts:
                xyz = np.asarray([p for p, _ in pts], dtype=np.float64)
                names = [n for _, n in pts]
                Re, te = ego[ego_tok]
                p_cam = (xyz @ Re.T + te) @ cs[cs_tok]["R"].T + cs[cs_tok]["t"]
                z = p_cam[:, 2]
                ok = z > 1e-3
                if ok.any():
                    K = cs[cs_tok]["K"]
                    u = K[0, 0] * p_cam[:, 0] / z + K[0, 2]
                    v = K[1, 1] * p_cam[:, 1] / z + K[1, 2]
                    inside = ok & (u >= 0) & (u < W) & (v >= 0) & (v < H)
                    for j in np.flatnonzero(inside):
                        if is_coco(names[j]):
                            rec["proj_coco"] += 1
                        else:
                            rec["proj_non"] += 1
            rec["proj_total"] = rec["proj_coco"] + rec["proj_non"]
            rows.append(rec)
    return rows


def scene_of() -> dict[str, str]:
    scene_name = {s["token"]: s["name"] for s in stream_array(str(DATA / "scene.json"))}
    return {s["token"]: scene_name.get(s["scene_token"], "?") for s in stream_array(str(DATA / "sample.json"))}


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    proj = projections()
    rec = json.loads((RESULTS / "nuscenes_mini_records.json").read_text(encoding="utf-8"))
    key = {(r["sample"], r["channel"]): r for r in rec}
    s2scene = scene_of()

    rows = []
    for p in proj:
        r = key.get((p["sample"], p["channel"]))
        if r is None:
            continue
        row = dict(p)
        row["scene"] = s2scene.get(p["sample"], "?")
        for t in THRESHOLDS:
            row[f"det_{t}"] = int(r["detector"][t])
        row["floor"] = int(r["n_at_floor"])
        rows.append(row)

    tot_proj = np.array([r["proj_total"] for r in rows], float)
    tot_coco = np.array([r["proj_coco"] for r in rows], float)
    tot_non = np.array([r["proj_non"] for r in rows], float)
    det = {t: np.array([r[f"det_{t}"] for r in rows], float) for t in THRESHOLDS}
    corr = {t: det[t] + tot_non for t in THRESHOLDS}

    def ratio_stats(d: np.ndarray) -> dict:
        ratio = d / np.maximum(tot_proj, 1)
        return {"mean_det": float(d.mean()), "median_ratio": float(np.median(ratio)),
                "iqr": [float(np.percentile(ratio, 25)), float(np.percentile(ratio, 75))]}

    # scene-clustered bootstrap: keyframe-level joint ratio (six cameras summed)
    rng = np.random.default_rng(20261203)
    scenes = sorted({r["scene"] for r in rows})
    joint_det: dict[str, float] = defaultdict(float)
    joint_proj: dict[str, float] = defaultdict(float)
    kf_scene: dict[str, str] = {}
    for r, d in zip(rows, det[PRIMARY]):
        joint_det[r["sample"]] += float(d)
        joint_proj[r["sample"]] += float(r["proj_total"])
        kf_scene[r["sample"]] = r["scene"]
    kfs = list(joint_det)
    kf_by_scene: dict[str, list] = defaultdict(list)
    for k in kfs:
        kf_by_scene[kf_scene[k]].append(k)
    point = sum(joint_det.values()) / sum(joint_proj.values())
    boot = []
    for _ in range(4000):
        pick = rng.choice(scenes, size=len(scenes), replace=True)
        ks = [k for s in pick for k in kf_by_scene[s]]
        pd = sum(joint_det[k] for k in ks)
        pp = sum(joint_proj[k] for k in ks)
        if pp:
            boot.append(pd / pp)
    ci = [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))]

    # joint per keyframe, three densities
    densities = {"projection": tot_proj, "coco_detector": det[PRIMARY],
                 "class_corrected": corr[PRIMARY]}
    all_densities = dict(densities)
    for t in THRESHOLDS:
        all_densities[f"corrected@{t}"] = corr[t]
    joint = {}
    per_sample = {}
    for name, arr in densities.items():
        by: dict[str, float] = defaultdict(float)
        for r, v in zip(rows, arr):
            by[r["sample"]] += float(v)
        vals = np.array(list(by.values()), float)
        per_sample[name] = by
        joint[name] = {"n": int(vals.size), "mean": float(vals.mean()),
                       "median": float(np.median(vals)), "p99": float(np.percentile(vals, 99)),
                       "max": float(vals.max())}

    curves, _ = load_curves()
    load = {}
    for host in ("amd64", "rdk"):
        for v in VARIANTS:
            s = curves[host][v]
            for name, arr in all_densities.items():
                chan_counts: dict[str, list] = defaultdict(list)
                for r, x in zip(rows, arr):
                    chan_counts[r["sample"]].append(float(x))
                per_frame = np.array([
                    F_HZ * float(service_at(np.array(c, float), s).sum()) / 1e6
                    for c in chan_counts.values()
                ])
                load[f"{host}|{v}|{name}"] = {
                    "mean_pct": float(100.0 * per_frame.mean()),
                    "max_pct": float(100.0 * per_frame.max()),
                }

    out = {
        "meta": {
            "generated_by": "analysis/nuscenes_class_gap.py",
            "n_camera_frames": int(len(rows)),
            "n_keyframes": int(len({r["sample"] for r in rows})),
            "n_scenes": int(len(scenes)),
            "primary_threshold": PRIMARY,
            "assumption": "class_corrected = detector(COCO) + projected non-COCO instances",
        },
        "class_counts": {
            "projected_total": float(tot_proj.mean()),
            "projected_coco": float(tot_coco.mean()),
            "projected_non_coco": float(tot_non.mean()),
            "non_coco_share": float(tot_non.sum() / max(tot_proj.sum(), 1)),
        },
        "per_threshold": {t: {**ratio_stats(det[t]), **{"corrected_mean": float(corr[t].mean())}}
                          for t in THRESHOLDS},
        "scene_bootstrap": {"n_scenes": int(len(scenes)), "joint_ratio": point, "ci95": ci},
        "joint": dict(joint),
        "load_pct_at_six_cameras": load,
    }
    (RESULTS / "nuscenes_class_gap.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    L = ["# Class gap, threshold sensitivity and scene stability of the mini-rig run\n",
         "Generated by `analysis/nuscenes_class_gap.py`.  The detector is COCO (80 classes); the",
         "projection counts all annotated instances; the two are therefore not the same object set.\n",
         f"- camera frames: {out['meta']['n_camera_frames']}, keyframes: {out['meta']['n_keyframes']}, "
         f"scenes: {out['meta']['n_scenes']}",
         f"- projected per camera frame: {out['class_counts']['projected_total']:.2f}, of which "
         f"COCO-mappable {out['class_counts']['projected_coco']:.2f} and other "
         f"{out['class_counts']['projected_non_coco']:.2f} "
         f"({out['class_counts']['non_coco_share']*100:.1f}%)",
         "",
         "| threshold | detector mean | class-corrected mean | median ratio det/proj |",
         "|---|---:|---:|---:|"]
    for t in THRESHOLDS:
        d = out["per_threshold"][t]
        L.append(f"| {t} | {d['mean_det']:.2f} | {d['corrected_mean']:.2f} | "
                 f"{d['median_ratio']:.3f} |")
    L.append("")
    L.append(f"Joint per keyframe ratio (detector at tau={PRIMARY} over projection): "
             f"**{point:.3f}**, scene-clustered 95% CI [{ci[0]:.3f}, {ci[1]:.3f}] over {len(scenes)} scenes.")
    L.append("")
    L.append("Joint per keyframe:\n")
    L.append("| density | mean | median | p99 | max |")
    L.append("|---|---:|---:|---:|---:|")
    for name, d in out["joint"].items():
        L.append(f"| {name} | {d['mean']:.1f} | {d['median']:.0f} | {d['p99']:.0f} | {d['max']:.0f} |")
    L.append("")
    L.append("Six-camera joint load, percent of one core (mean / worst keyframe):\n")
    L.append("| host | variant | projection | COCO detector | class-corrected |")
    L.append("|---|---|---:|---:|---:|")
    for host in ("amd64", "rdk"):
        for v in VARIANTS:
            row = [out["load_pct_at_six_cameras"][f"{host}|{v}|{name}"] for name in
                   ("projection", "coco_detector", "class_corrected")]
            L.append(f"| {host} | {v} | " + " | ".join(
                f"{r['mean_pct']:.2f} / {r['max_pct']:.2f}" for r in row) + " |")
    L.append("")
    (RESULTS / "nuscenes_class_gap.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
