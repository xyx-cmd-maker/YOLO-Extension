"""audit_projection_multiplicity.py — 投影重数审计（只读，不改原始数据）。

目的：§4.1 声称 104,859 个"多余投影"来自同一物体被两台重叠相机看到。
本脚本按 **annotation instance** 统计它实际落进了几个相机视野，
以判断该解释是否成立（是否只有 2 台、是否存在 3 台及以上、是否存在 0 台）。

复用 nuscenes_trace.py 的解析与投影代码，不重复实现。

用法：
    python analysis/audit_projection_multiplicity.py --limit 2000
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nuscenes_trace import CAM_CHANNELS, DATA, quat_to_R, stream_array  # noqa: E402


def main() -> None:
    limit = 2000
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    sensor_channel = {s["token"]: s["channel"]
                      for s in stream_array(os.path.join(DATA, "sensor.json"))}

    cs = {}
    for c in stream_array(os.path.join(DATA, "calibrated_sensor.json")):
        R = quat_to_R(c["rotation"]).T
        cs[c["token"]] = {
            "K": (np.array(c["camera_intrinsic"], dtype=np.float64)
              if c["camera_intrinsic"] else None),
            "R": R,
            "t": -R @ np.array(c["translation"], dtype=np.float64),
            "channel": sensor_channel.get(c["sensor_token"], ""),
        }

    frames = defaultdict(list)          # sample_token -> [(cs_tok, ego_tok, W, H)]
    need_ego = set()
    seen = set()
    for sd in stream_array(os.path.join(DATA, "sample_data.json")):
        if not sd["is_key_frame"]:
            continue
        c = cs[sd["calibrated_sensor_token"]]
        if c["channel"] not in CAM_CHANNELS or c["K"] is None:
            continue
        stok = sd["sample_token"]
        if stok not in seen:
            if len(seen) >= limit:
                break
            seen.add(stok)
        frames[stok].append((sd["calibrated_sensor_token"], sd["ego_pose_token"],
                             sd["width"], sd["height"]))
        need_ego.add(sd["ego_pose_token"])

    ego = {}
    for ep in stream_array(os.path.join(DATA, "ego_pose.json")):
        if ep["token"] in need_ego:
            R = quat_to_R(ep["rotation"])
            ego[ep["token"]] = (R.T, -R.T @ np.array(ep["translation"], dtype=np.float64))
            if len(ego) == len(need_ego):
                break

    # 按 sample 收 annotation（保留 token，便于逐个统计）
    ann = defaultdict(list)
    for a in stream_array(os.path.join(DATA, "sample_annotation.json")):
        if a["sample_token"] in frames:
            ann[a["sample_token"]].append(np.asarray(a["translation"], dtype=np.float64))

    hist = Counter()          # 每个 annotation 落进的相机数
    n_ann_total = 0
    total_projections = 0
    for stok, cams in frames.items():
        pts = ann.get(stok, [])
        if not pts:
            continue
        pts = np.asarray(pts, dtype=np.float64)
        n_ann_total += len(pts)
        views = np.zeros(len(pts), dtype=np.int32)
        for (cs_tok, ego_tok, W, H) in cams:
            Re, te = ego[ego_tok]
            p_ego = pts @ Re.T + te
            c = cs[cs_tok]
            p_cam = p_ego @ c["R"].T + c["t"]
            z = p_cam[:, 2]
            ok = z > 1e-3
            if not ok.any():
                continue
            uv = (c["K"] @ p_cam[ok].T).T
            u = uv[:, 0] / uv[:, 2]
            v = uv[:, 1] / uv[:, 2]
            inside = (u >= 0) & (u < W) & (v >= 0) & (v < H)
            idx = np.where(ok)[0][inside]
            views[idx] += 1
        total_projections += int(views.sum())
        for k in views:
            hist[int(k)] += 1

    print(f"samples audited          : {len(frames)}")
    print(f"annotations audited      : {n_ann_total}")
    print(f"in-image projections     : {total_projections}")
    print(f"surplus (proj - ann)     : {total_projections - n_ann_total} "
          f"({(total_projections - n_ann_total) / max(1, n_ann_total) * 100:.2f}% of annotations)")
    print("\nviews-per-annotation histogram:")
    for k in sorted(hist):
        print(f"  {k} camera(s): {hist[k]:8d}  ({hist[k] / n_ann_total * 100:5.2f}%)")
    surplus_from_3plus = sum(hist[k] * (k - 1) for k in hist if k >= 3)
    total_surplus = total_projections - n_ann_total
    print(f"\nsurplus contributed by instances seen in >=3 cameras: "
          f"{surplus_from_3plus} / {total_surplus} "
          f"({surplus_from_3plus / max(1, total_surplus) * 100:.1f}% of surplus)")
    print(f"instances seen in exactly 2 cameras: {hist.get(2, 0)}")
    print(f"instances seen in 0 cameras       : {hist.get(0, 0)}")

    out = {
        "samples": len(frames),
        "annotations": n_ann_total,
        "projections": total_projections,
        "surplus": total_surplus,
        "views_hist": {str(k): v for k, v in sorted(hist.items())},
        "surplus_from_ge3": surplus_from_3plus,
    }
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "results", "projection_multiplicity_audit.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print("\nwrote", p)


if __name__ == "__main__":
    main()
