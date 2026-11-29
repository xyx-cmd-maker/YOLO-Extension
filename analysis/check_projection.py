"""check_projection.py — 校验 3D→像素投影的坐标系是否正确。

两项检查：
  A) 点检：ego 前方 10 m 的点 (10,0,0) 投到 CAM_FRONT，应落在图像中心附近（p_cam≈(0,0,10)）。
  B) 统计：ego 前方 / 后方的目标，分别被哪个相机看到（应分别为 CAM_FRONT / CAM_BACK 为主）。

用法： python analysis/check_projection.py [--limit N]
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nuscenes_trace import DATA, quat_to_R, stream_array  # noqa: E402


def main() -> None:
    limit = 300
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    sensor_channel = {s["token"]: s["channel"] for s in stream_array(os.path.join(DATA, "sensor.json"))}
    cs = {}
    for c in stream_array(os.path.join(DATA, "calibrated_sensor.json")):
        if not c["camera_intrinsic"]:
            continue
        R_cs = quat_to_R(c["rotation"])
        cs[c["token"]] = {
            "K": np.array(c["camera_intrinsic"], dtype=np.float64),
            "R": R_cs.T,
            "t": -R_cs.T @ np.array(c["translation"], dtype=np.float64),
            "ch": sensor_channel.get(c["sensor_token"], ""),
        }

    # ---- A) 点检 CAM_FRONT
    front = next(v for v in cs.values() if v["ch"] == "CAM_FRONT")
    p_cam = front["R"] @ np.array([10.0, 0.0, 0.0]) + front["t"]
    u = front["K"][0, 0] * p_cam[0] / p_cam[2] + front["K"][0, 2]
    v = front["K"][1, 1] * p_cam[1] / p_cam[2] + front["K"][1, 2]
    print(f"[A] ego(10,0,0) -> cam {np.round(p_cam,3)}  pixel=({u:.1f},{v:.1f})  K={front['K'].tolist()}")

    # ---- B) 统计
    frames = defaultdict(list)
    need_ego = set()
    seen = set()
    for sd in stream_array(os.path.join(DATA, "sample_data.json")):
        if not sd["is_key_frame"]:
            continue
        c = cs.get(sd["calibrated_sensor_token"])
        if c is None:
            continue
        stok = sd["sample_token"]
        if stok not in seen:
            if len(seen) >= limit:
                break
            seen.add(stok)
        frames[stok].append((c["ch"], sd["calibrated_sensor_token"], sd["ego_pose_token"],
                             sd["width"], sd["height"]))
        need_ego.add(sd["ego_pose_token"])

    ego = {}
    for ep in stream_array(os.path.join(DATA, "ego_pose.json")):
        if ep["token"] in need_ego:
            R = quat_to_R(ep["rotation"])
            ego[ep["token"]] = (R.T, -R.T @ np.array(ep["translation"], dtype=np.float64))
            if len(ego) == len(need_ego):
                break

    ann = defaultdict(list)
    for a in stream_array(os.path.join(DATA, "sample_annotation.json")):
        if a["sample_token"] in frames:
            ann[a["sample_token"]].append(a["translation"])

    ahead_tot = ahead_front = back_tot = back_back = 0
    for stok, cams in frames.items():
        pts = np.asarray(ann.get(stok, []), dtype=np.float64)
        if pts.size == 0:
            continue
        ep_tok = cams[0][2]
        Re, te = ego[ep_tok]
        p_ego = pts @ Re.T + te
        for (ch, cs_tok, _, W, H) in cams:
            c = cs[cs_tok]
            p_cam = p_ego @ c["R"].T + c["t"]
            z = p_cam[:, 2]
            ok = z > 1e-3
            u = np.where(ok, c["K"][0, 0] * p_cam[:, 0] / np.where(ok, z, 1) + c["K"][0, 2], -1)
            v = np.where(ok, c["K"][1, 1] * p_cam[:, 1] / np.where(ok, z, 1) + c["K"][1, 2], -1)
            inside = ok & (u >= 0) & (u < W) & (v >= 0) & (v < H)
            if ch == "CAM_FRONT":
                ahead = (p_ego[:, 0] > 5) & (np.abs(p_ego[:, 1]) < 8)
                ahead_tot += int(ahead.sum())
                ahead_front += int((ahead & inside).sum())
            if ch == "CAM_BACK":
                back = (p_ego[:, 0] < -5) & (np.abs(p_ego[:, 1]) < 8)
                back_tot += int(back.sum())
                back_back += int((back & inside).sum())

    print(f"[B] ahead objects={ahead_tot}  seen in CAM_FRONT={ahead_front} "
          f"({100*ahead_front/max(1,ahead_tot):.1f}%)")
    print(f"[B] behind objects={back_tot}  seen in CAM_BACK ={back_back} "
          f"({100*back_back/max(1,back_tot):.1f}%)")
    print("期望：两行都高（>70%）。若前后互换（ahead 被 CAM_BACK 看到），则坐标系有 180° 错误。")


if __name__ == "__main__":
    main()
