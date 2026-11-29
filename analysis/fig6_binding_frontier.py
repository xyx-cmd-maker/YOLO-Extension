"""fig6_binding_frontier.py — 图 6：接收端成本曲线 + binding 前沿 v2。

左图：实测 S(n) 曲线、n<=32 线性拟合、n>=32 幂律外推，标出"拐点"。
右图：**可行域**——给定每相机对象数 n，单核在 30 Hz 下最多能带多少台相机
      （超过即 binding），叠加真实密度区间与 W2–W4 设计点。

右图的读法：点落在曲线**下方**=可行；落在**上方**=该工况会 binding。

输出： results/figures/fig6_binding_frontier.png
"""

from __future__ import annotations

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
FIG = os.path.join(RES, "figures")
os.makedirs(FIG, exist_ok=True)

HZ = 30.0
CORES = (0.5, 1.0, 2.0)


def main() -> None:
    with open(os.path.join(RES, "service_model.json"), encoding="utf-8") as f:
        sm = json.load(f)
    cn = np.asarray(sm["curve_n"], dtype=float)
    cu = np.asarray(sm["curve_us"], dtype=float)
    k = float(sm["exponent_ge32"])
    lin = sm["linear_le32"]

    ns = np.arange(1, int(cn[-1]) + 1)          # 不越过最后一个实测点（§3.3：n>300 不外推）
    S = np.interp(ns, cn, cu)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 3.8))

    # ---- 左：S(n)（只画实测点 + n<=32 的线性拟合；不再画幂律外推）
    ax1.plot(cn, cu, "o", color="#1f4e79", ms=5,
             label="measured, json+greedy (3 sessions, pinned)")
    ax1.plot(ns[ns <= 32], lin["a_us"] + lin["c_us_per_obj"] * ns[ns <= 32],
             "-", color="#c00000", lw=1.4,
             label=f"linear $S(n)$={lin['a_us']:.2f}+{lin['c_us_per_obj']:.2f}$n$ ($R^2$={lin['r2']:.3f})")
    ax1.axvline(cn[np.argmin(cu / cn)], color="green", ls=":", lw=1)
    ax1.set_xlabel("objects per camera per message, $n$")
    ax1.set_ylabel("receiver service time $S(n)$ ($\\mu$s)")
    ax1.set_title("Measured receiver cost (baseline implementation)", fontsize=9)
    ax1.legend(fontsize=7, loc="upper left")
    ax1.grid(alpha=0.3)

    # ---- 右：可行域
    for c in CORES:
        n_cam_max = c * 1e6 / (HZ * S)
        ax2.plot(ns, n_cam_max, "-", lw=1.8,
                 label=f"{c:g} core" if c != 1.0 else "1 core (reference)")
    ax2.set_xlabel("objects per camera per message, $n$")
    ax2.set_ylabel("cameras sustainable at 30 Hz")
    ax2.set_xlim(0, 320)
    ax2.set_ylim(0, 30)

    # 真实密度区间（nuScenes: mean 6.2 / p99 30 / max 77，6 相机）
    ax2.plot([6.2, 77], [6, 6], "-", color="black", lw=6, alpha=0.25,
             label="real density (6 cameras)")
    for x, lab in ((6.2, "mean"), (30, "p99"), (77, "max")):
        ax2.plot([x], [6], "o", color="black", ms=5)
        ax2.annotate(lab, (x, 6), textcoords="offset points", xytext=(0, 8),
                     ha="center", fontsize=7)

    # 设计点
    pts = {"W2\n5x100": (100, 5), "W3\n8x200": (200, 8), "W4\n12x300": (300, 12)}
    for lab, (x, y) in pts.items():
        ax2.plot([x], [y], "s", color="#c00000", ms=6)
        ax2.annotate(lab, (x, y), textcoords="offset points", xytext=(6, -12),
                     fontsize=7, color="#c00000")

    ax2.set_title("Feasible region: below the line = schedulable, above = binding", fontsize=9)
    ax2.legend(fontsize=7, loc="upper right")
    ax2.grid(alpha=0.3)

    fig.tight_layout()
    out = os.path.join(FIG, "fig6_binding_frontier.png")
    fig.savefig(out, dpi=300)
    fig.savefig(out.replace(".png", ".pdf"))
    plt.close(fig)

    # 关键数字
    for n in (6.2, 30, 77, 100, 200, 300):
        s = float(np.interp(n, ns, S))
        print(f"n={n:6.1f}  S={s:8.1f} us  max_cams(1core)={1e6/(HZ*s):6.2f}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
