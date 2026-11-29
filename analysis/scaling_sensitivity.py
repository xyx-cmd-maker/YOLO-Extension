"""scaling_sensitivity.py — 目标 SoC 比 x86 慢 k 倍时，结论会不会翻转。

动机：我们只在 x86 上测了接收端成本（下界）。若评审问"Jetson 上慢 3 倍呢"，
必须能立刻回答。本脚本算两件事：

  1) 每个工作负载在 1x/2x/3x/5x 成本下的接收端占用
  2) **翻转倍数** k* = 1 / load_1x —— 目标 SoC 要比 x86 慢多少倍才会 binding

输出： results/scaling_sensitivity.md + .json
"""

from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
SERVICE = os.path.join(RES, "service_model.json")
CAP = os.path.join(RES, "capacity_map.json")

HZ = 30.0
CORES = 1.0
SCALES = (1, 2, 3, 5)


def main() -> None:
    with open(SERVICE, encoding="utf-8") as f:
        sm = json.load(f)
    cn = sm["curve_n"]
    cu = sm["curve_us"]

    def S(n: float) -> float:
        if n <= cn[0]:
            return cu[0]
        if n >= cn[-1]:
            k = sm["exponent_ge32"]
            return cu[-1] * (n / cn[-1]) ** k
        for i in range(1, len(cn)):
            if n <= cn[i]:
                x0, x1, y0, y1 = cn[i - 1], cn[i], cu[i - 1], cu[i]
                return y0 + (y1 - y0) * (n - x0) / (x1 - x0)
        return cu[-1]

    # (name, cameras, objects/camera)
    cases = [
        ("R-mean  (nuScenes mean)", 6, 6.20),
        ("R-p99   (nuScenes p99)", 6, 30.0),
        ("R-max   (nuScenes max)", 6, 77.0),
        ("W2 5x100", 5, 100.0),
        ("W3 8x200", 8, 200.0),
        ("W4 12x300", 12, 300.0),
    ]

    rows = []
    for name, ncam, nobj in cases:
        s_us = S(nobj)
        load1 = ncam * HZ * s_us * 1e-6 / CORES
        rows.append({
            "case": name, "cameras": ncam, "objects": nobj,
            "S_us": s_us, "load_1x": load1,
            "flip_scale": (1.0 / load1) if load1 > 0 else float("inf"),
            "loads": {f"{k}x": load1 * k for k in SCALES},
        })

    with open(os.path.join(RES, "scaling_sensitivity.json"), "w", encoding="utf-8") as f:
        json.dump({"cores": CORES, "hz": HZ, "rows": rows}, f, indent=2, ensure_ascii=False)

    L = ["### 表 D1 目标 SoC 比 x86 慢 k 倍时的接收端占用（6/8/12 相机 @30 Hz，1 核）\n",
         "| 工况 | 相机 | 对象/相机 | S(n) | 1× | 2× | 3× | 5× | 翻转倍数 k* |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        l = r["loads"]
        kstar = r["flip_scale"]
        kstr = "已 binding" if kstar < 1 else f"{kstar:.1f}×"
        L.append(f"| {r['case']} | {r['cameras']} | {r['objects']:.0f} | {r['S_us']:.0f} us | "
                 f"{l['1x']*100:.0f}% | {l['2x']*100:.0f}% | {l['3x']*100:.0f}% | "
                 f"{l['5x']*100:.0f}% | {kstr} |")
    md = "\n".join(L)
    with open(os.path.join(RES, "scaling_sensitivity.md"), "w", encoding="utf-8") as f:
        f.write(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
