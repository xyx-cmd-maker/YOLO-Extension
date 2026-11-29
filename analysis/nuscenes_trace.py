"""nuscenes_trace.py — 从 nuScenes metadata 还原"每相机每帧目标数"时间序列。

输入（只读）：G:\\yolo26-extension\\data\\nuscenes\\v1.0-trainval\\*.json
输出：
    results/nuscenes_trace.md          统计表（人读）
    results/nuscenes_trace.json        聚合统计（机器读）
    results/nuscenes_counts.npz        每帧每相机的目标数（供仿真按经验分布采样）

做法：
  1) 只取 is_key_frame=True 的相机 sample_data（6 个 CAM_* 通道）
  2) 把 sample_annotation 的 3D 框中心从 global 投到 ego，再投到相机，再用 K 投到像素
  3) 落在图像内且 z>0 的框计入该相机该帧的目标数

依赖：numpy（本机 2.5.2）。无 devkit、无网络。

用法：
    python analysis/nuscenes_trace.py            # 全量
    python analysis/nuscenes_trace.py --limit 40 # 只跑 40 帧（冒烟）
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

import numpy as np

DATA = r"G:\yolo26-extension\data\nuscenes\v1.0-trainval"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results")

CAM_CHANNELS = ("CAM_FRONT", "CAM_FRONT_RIGHT", "CAM_BACK_RIGHT",
                "CAM_BACK", "CAM_BACK_LEFT", "CAM_FRONT_LEFT")


def stream_array(path: str, chunk: int = 1 << 22):
    """流式解析顶层 JSON 数组，逐个 yield 对象（内存友好）。"""
    dec = json.JSONDecoder()
    with open(path, encoding="utf-8") as f:
        buf = f.read(chunk)
        pos = 0
        started = False
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if not started:
                if pos >= len(buf):
                    more = f.read(chunk)
                    if not more:
                        return
                    buf, pos = more, 0
                    continue
                if buf[pos] == "[":
                    started = True
                    pos += 1
                    continue
                raise ValueError("not a JSON array: " + path)
            if pos >= len(buf) - 1:
                more = f.read(chunk)
                if not more:
                    return
                buf, pos = buf[pos:] + more, 0
                continue
            try:
                obj, end = dec.raw_decode(buf, pos)
            except json.JSONDecodeError:
                more = f.read(chunk)
                if not more:
                    return
                buf, pos = buf[pos:] + more, 0
                continue
            yield obj
            pos = end


def quat_to_R(q):
    """nuScenes 四元数 [w,x,y,z] -> 3x3 旋转矩阵。"""
    w, x, y, z = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ], dtype=np.float64)


def main() -> None:
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    print("[1/5] sensor / calibrated_sensor ...")
    sensor_channel = {}
    for s in stream_array(os.path.join(DATA, "sensor.json")):
        sensor_channel[s["token"]] = s["channel"]

    cs = {}
    for c in stream_array(os.path.join(DATA, "calibrated_sensor.json")):
        cs[c["token"]] = {
            "K": np.array(c["camera_intrinsic"], dtype=np.float64) if c["camera_intrinsic"] else None,
            "R": quat_to_R(c["rotation"]).T,      # ego <- cam  =>  取转置得 cam <- ego
            "t": -quat_to_R(c["rotation"]).T @ np.array(c["translation"], dtype=np.float64),
            "channel": sensor_channel.get(c["sensor_token"], ""),
        }

    print("[2/5] sample_data (keyframe cameras) ...")
    # sample_token -> list of (channel, cs_token, ego_token, W, H)
    frames = defaultdict(list)
    need_ego = set()
    n_sd = 0
    seen = set()
    for sd in stream_array(os.path.join(DATA, "sample_data.json")):
        n_sd += 1
        if not sd["is_key_frame"]:
            continue
        c = cs[sd["calibrated_sensor_token"]]
        if c["channel"] not in CAM_CHANNELS:
            continue
        stok = sd["sample_token"]
        if stok not in seen:
            if limit and len(seen) >= limit:
                break          # 只在样本边界处截断，避免破坏一帧的 6 个相机
            seen.add(stok)
        frames[stok].append(
            (c["channel"], sd["calibrated_sensor_token"], sd["ego_pose_token"],
             sd["width"], sd["height"]))
        need_ego.add(sd["ego_pose_token"])
    print(f"      sample_data entries={n_sd}  keyframes={len(frames)}  "
          f"cam-frames={sum(len(v) for v in frames.values())}")

    print("[3/5] ego_pose (only needed) ...")
    ego = {}
    n_ep = 0
    for ep in stream_array(os.path.join(DATA, "ego_pose.json")):
        n_ep += 1
        if ep["token"] in need_ego:
            R = quat_to_R(ep["rotation"])
            ego[ep["token"]] = (R.T, -R.T @ np.array(ep["translation"], dtype=np.float64))
            if len(ego) == len(need_ego):
                break
    print(f"      ego_pose scanned={n_ep}  kept={len(ego)}")

    print("[4/5] sample_annotation -> per-sample 3D centres ...")
    ann = defaultdict(list)
    n_ann = 0
    for a in stream_array(os.path.join(DATA, "sample_annotation.json")):
        if a["sample_token"] in frames:
            ann[a["sample_token"]].append(a["translation"])
            n_ann += 1
    print(f"      annotations kept={n_ann}  samples={len(ann)}")

    print("[5/5] projecting ...")
    counts = []            # 每个 (sample, camera) 一个计数
    chan_of = []
    for stok, cams in frames.items():
        pts = np.asarray(ann.get(stok, []), dtype=np.float64)
        if pts.size == 0:
            for (ch, _, _, _, _) in cams:
                counts.append(0)
                chan_of.append(ch)
            continue
        for (ch, cs_tok, ego_tok, W, H) in cams:
            Re, te = ego[ego_tok]
            p_ego = pts @ Re.T + te                     # global -> ego
            c = cs[cs_tok]
            p_cam = p_ego @ c["R"].T + c["t"]           # ego -> cam
            z = p_cam[:, 2]
            ok = z > 1e-3
            if not ok.any():
                counts.append(0)
                chan_of.append(ch)
                continue
            K = c["K"]
            u = K[0, 0] * p_cam[:, 0] / z + K[0, 2]
            v = K[1, 1] * p_cam[:, 1] / z + K[1, 2]
            inside = ok & (u >= 0) & (u < W) & (v >= 0) & (v < H)
            counts.append(int(inside.sum()))
            chan_of.append(ch)

    counts = np.asarray(counts, dtype=np.int32)
    chan_of = np.asarray(chan_of)

    stats = {}
    for ch in CAM_CHANNELS:
        m = chan_of == ch
        if not m.any():
            continue
        c = counts[m]
        stats[ch] = {
            "n_frames": int(c.size),
            "mean": float(c.mean()),
            "std": float(c.std()),
            "cv": float(c.std() / c.mean()) if c.mean() > 0 else 0.0,
            "p50": float(np.percentile(c, 50)),
            "p90": float(np.percentile(c, 90)),
            "p99": float(np.percentile(c, 99)),
            "p999": float(np.percentile(c, 99.9)),
            "max": int(c.max()),
        }
    allc = counts
    overall = {
        "n_frames_total": int(allc.size),
        "mean": float(allc.mean()),
        "cv": float(allc.std() / allc.mean()) if allc.mean() > 0 else 0.0,
        "p50": float(np.percentile(allc, 50)),
        "p90": float(np.percentile(allc, 90)),
        "p99": float(np.percentile(allc, 99)),
        "p999": float(np.percentile(allc, 99.9)),
        "max": int(allc.max()),
    }

    os.makedirs(OUT, exist_ok=True)
    np.savez_compressed(os.path.join(OUT, "nuscenes_counts.npz"),
                        counts=counts, channel=chan_of)
    with open(os.path.join(OUT, "nuscenes_trace.json"), "w", encoding="utf-8") as f:
        json.dump({"per_channel": stats, "overall": overall,
                   "source": "nuScenes v1.0-trainval metadata (keyframes only)",
                   "note": "counts = 3D box centres projecting inside the image"},
                  f, indent=2, ensure_ascii=False)

    L = ["### 表 C1 nuScenes 真实「每相机每帧目标数」（关键帧，6 相机，3D 框中心投影）\n",
         "| 通道 | 帧数 | mean | CV | p50 | p90 | p99 | p99.9 | max |",
         "|---|---|---|---|---|---|---|---|---|"]
    order = list(CAM_CHANNELS) + ["ALL"]
    for ch in order:
        d = overall if ch == "ALL" else stats.get(ch)
        if not d:
            continue
        L.append(f"| {ch} | {d['n_frames_total'] if ch=='ALL' else d['n_frames']} | "
                 f"{d['mean']:.2f} | {d['cv']:.2f} | {d['p50']:.0f} | {d['p90']:.0f} | "
                 f"{d['p99']:.0f} | {d['p999']:.0f} | {d['max']} |")
    md = "\n".join(L)
    with open(os.path.join(OUT, "nuscenes_trace.md"), "w", encoding="utf-8") as f:
        f.write(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
