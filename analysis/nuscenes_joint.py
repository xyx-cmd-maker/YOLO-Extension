"""nuscenes_joint.py — 真·六相机联合分布（按 keyframe，带 scene 聚类）。

回答 an internal manuscript audit 的 C-05：原 `nuscenes_trace.py` 只把每相机
的计数平铺存下，丢了 sample_token，因此无法还原"同一 keyframe 上六个相机同时
看到多少目标"。§4.4 的 R-max 因此只能写成"把单相机最大值复制到六个相机"的代理。
本脚本重投影一次，保留 (sample_token, scene_token, channel) 三元组，并计算：

  * 每个 keyframe 的联合 sum / max；
  * 32 B 记录下六相机的链路上行占用。

接收端占用（按实现取实测 S(0)、含 scene 聚类 bootstrap CI）**不在本脚本产生**：
它是 `analysis/joint_per_variant.py` 的唯一职责，后者回填本 JSON 的 `receiver_load_pct`。
这样同一字段只有一个生产者、一套口径（CODEX C-01 / P0-01）。

输出：results/nuscenes_joint.json / .md / .npz
用法：
    python analysis/nuscenes_joint.py              # 从 nuScenes 原始标注重投影
    python analysis/nuscenes_joint.py --limit N    # 只取前 N 个六相机齐全的 keyframe
    python analysis/nuscenes_joint.py --from-npz   # 用已存矩阵重算（不需要标注数据）
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nuscenes_trace as nt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results")
DATA = nt.DATA
CAMS = list(nt.CAM_CHANNELS)
HZ = 30.0


def _emit(M: np.ndarray, scenes_arr: np.ndarray, toks=None, rebuilt: bool = True) -> None:
    """写 workload 字段（JSON + md）。接收端占用不在此处产生。"""
    jsum = M.sum(axis=1)
    jmax = M.max(axis=1)
    mean_cam = float(M.mean())

    doc = {
        "generated_by": "analysis/nuscenes_joint.py",
        "matrix_source": ("rebuilt from nuScenes annotations"
                          if rebuilt else "results/nuscenes_joint.npz (--from-npz)"),
        "keyframes_used": int(M.shape[0]),
        "keyframes_with_all_six": int(M.shape[0]),
        "scenes": int(len(np.unique(scenes_arr))),
        "per_camera_mean": round(mean_cam, 3),
        "joint_sum": {
            "mean": round(float(jsum.mean()), 2),
            "median": round(float(np.median(jsum)), 1),
            "p90": round(float(np.percentile(jsum, 90)), 1),
            "p99": round(float(np.percentile(jsum, 99)), 1),
            "p999": round(float(np.percentile(jsum, 99.9)), 1),
            "max": int(jsum.max()),
        },
        "joint_max_per_frame": {
            "mean": round(float(jmax.mean()), 2),
            "p99": round(float(np.percentile(jmax, 99)), 1),
            "max": int(jmax.max()),
        },
        "receiver_load_pct": None,
        "link_load_pct_32B": round(6 * HZ * mean_cam * (32 + 16) / (100e6 / 8 * 0.90) * 100, 3),
        "field_owners": {
            "keyframes_used": "analysis/nuscenes_joint.py",
            "keyframes_with_all_six": "analysis/nuscenes_joint.py",
            "scenes": "analysis/nuscenes_joint.py",
            "joint_sum": "analysis/nuscenes_joint.py",
            "joint_max_per_frame": "analysis/nuscenes_joint.py",
            "link_load_pct_32B": "analysis/nuscenes_joint.py",
            "receiver_load_pct": "analysis/joint_per_variant.py",
        },
    }

    with open(os.path.join(OUT, "nuscenes_joint.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    if rebuilt and toks is not None:
        np.savez_compressed(os.path.join(OUT, "nuscenes_joint.npz"),
                            counts=M, scenes=scenes_arr,
                            samples=np.asarray(toks), channels=np.asarray(CAMS))

    L = ["### 真·六相机联合分布（每条 keyframe 一行）\n",
         f"- keyframes: {doc['keyframes_used']}（六相机齐全 {doc['keyframes_with_all_six']}），scenes: {doc['scenes']}",
         f"- 单相机均值: {doc['per_camera_mean']}",
         f"- 矩阵来源: {doc['matrix_source']}",
         "",
         "| 量 | mean | median | p90 | p99 | p99.9 | max |",
         "|---|---:|---:|---:|---:|---:|---:|",
         f"| 联合 sum（六相机同帧对象总数） | {doc['joint_sum']['mean']} | {doc['joint_sum']['median']} | "
         f"{doc['joint_sum']['p90']} | {doc['joint_sum']['p99']} | {doc['joint_sum']['p999']} | {doc['joint_sum']['max']} |",
         "",
         "接收端占用（receiver load）不在此表：它由 `analysis/joint_per_variant.py` 按实现逐条写入",
         "`results/joint_per_variant.md`，并回填本 JSON 的 `receiver_load_pct`。",
         ]
    with open(os.path.join(OUT, "nuscenes_joint.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


def main() -> None:
    if "--from-npz" in sys.argv:
        p = os.path.join(OUT, "nuscenes_joint.npz")
        if not os.path.exists(p):
            raise SystemExit(f"{p} not found; run without --from-npz to build it")
        d = np.load(p, allow_pickle=False)
        M = d["counts"].astype(np.int32)
        scenes_arr = d["scenes"]
        print(f"[from-npz] matrix={M.shape}")
        _emit(M, scenes_arr, rebuilt=False)
        return

    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    print("[1/6] sensor / calibrated_sensor ...")
    sensor_channel = {s["token"]: s["channel"] for s in nt.stream_array(os.path.join(DATA, "sensor.json"))}
    cs = {}
    for c in nt.stream_array(os.path.join(DATA, "calibrated_sensor.json")):
        R = nt.quat_to_R(c["rotation"]).T
        cs[c["token"]] = {
            "K": np.array(c["camera_intrinsic"], dtype=np.float64) if c["camera_intrinsic"] else None,
            "R": R,
            "t": -R @ np.array(c["translation"], dtype=np.float64),
            "channel": sensor_channel.get(c["sensor_token"], ""),
        }

    print("[2/6] sample_data (keyframe cameras) ...")
    frames = defaultdict(list)
    need_ego = set()
    seen = set()
    for sd in nt.stream_array(os.path.join(DATA, "sample_data.json")):
        if not sd["is_key_frame"]:
            continue
        c = cs[sd["calibrated_sensor_token"]]
        if c["channel"] not in nt.CAM_CHANNELS:
            continue
        stok = sd["sample_token"]
        if stok not in seen:
            seen.add(stok)
        frames[stok].append((c["channel"], sd["calibrated_sensor_token"],
                             sd["ego_pose_token"], sd["width"], sd["height"]))
        need_ego.add(sd["ego_pose_token"])
    full = [k for k, v in frames.items() if len({c[0] for c in v}) == 6]
    if limit:
        full = full[:limit]
    print(f"      keyframes={len(frames)}  complete={len(full)}  "
          f"cam-frames={sum(len(v) for v in frames.values())}")

    print("[3/6] ego_pose ...")
    ego = {}
    for ep in nt.stream_array(os.path.join(DATA, "ego_pose.json")):
        if ep["token"] in need_ego:
            R = nt.quat_to_R(ep["rotation"])
            ego[ep["token"]] = (R.T, -R.T @ np.array(ep["translation"], dtype=np.float64))
            if len(ego) == len(need_ego):
                break

    print("[4/6] sample_annotation ...")
    ann = defaultdict(list)
    for a in nt.stream_array(os.path.join(DATA, "sample_annotation.json")):
        if a["sample_token"] in frames:
            ann[a["sample_token"]].append(a["translation"])

    print("[5/6] sample -> scene ...")
    scene_of = {}
    for s in nt.stream_array(os.path.join(DATA, "sample.json")):
        scene_of[s["token"]] = s["scene_token"]

    print("[6/6] projecting ...")
    toks, scenes, mats = [], [], []
    for stok in full:
        pts = np.asarray(ann.get(stok, []), dtype=np.float64)
        row = {}
        for (ch, cs_tok, ego_tok, W, H) in frames[stok]:
            if pts.size == 0:
                row[ch] = 0
                continue
            Re, te = ego[ego_tok]
            p = (pts @ Re.T + te) @ cs[cs_tok]["R"].T + cs[cs_tok]["t"]
            z = p[:, 2]
            ok = z > 1e-3
            if not ok.any():
                row[ch] = 0
                continue
            K = cs[cs_tok]["K"]
            u = K[0, 0] * p[:, 0] / z + K[0, 2]
            v = K[1, 1] * p[:, 1] / z + K[1, 2]
            row[ch] = int((ok & (u >= 0) & (u < W) & (v >= 0) & (v < H)).sum())
        toks.append(stok)
        scenes.append(scene_of.get(stok, ""))
        mats.append([row[ch] for ch in CAMS])

    M = np.asarray(mats, dtype=np.int32)
    if M.size == 0:
        raise SystemExit("no complete six-camera keyframe was collected; aborting")
    print(f"      matrix={M.shape}  mean per camera={M.mean():.2f}")

    _emit(M, np.asarray(scenes), toks=toks, rebuilt=True)


if __name__ == "__main__":
    main()
