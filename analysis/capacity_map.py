"""capacity_map.py — 静态容量与接收端可行性图。

回答两个问题：
  1) 哪条链路在哪个工作负载下会 binding（利用率 >= 100%）？
  2) 接收端（融合/跟踪）在哪个工作负载下会 binding（每帧服务时间 >= 帧周期）？

接收端模型：每相机每帧一条 message，服务时间
    S(n, r) = a + (b0 + b1 * r) * n
其中 n = 对象数, r = 每条记录字节数（解析成本随记录变长而升高）。

用法：  python capacity_map.py
输出：  results/capacity_map.json + stdout 的 markdown 表
"""

from __future__ import annotations

import json
import math
import os

# ---------------------------------------------------------------- 参数（可改）
ENVELOPE_B = 16          # 每条记录的封装/头开销（字节）
A_S = 200e-6             # 每条 message 的固定成本（反序列化+簿记）
B0_S = 20e-6             # 每条对象的固定成本（关联/更新）
B1_S = 0.20e-6           # 每条对象每字节的额外解析成本
CORES = 1.0              # 接收端可用核心数（与其它消费功能共享时为 0.5~1.0）

# 有效载荷吞吐（B/s）。推导见 docs/premise_math.py：已扣除帧头与位填充。
LINKS = {
    "CAN classic 500 kbit/s": 30_800.0,
    "CAN FD 2 Mbit/s (64B)": 199_700.0,
    "CAN FD 5 Mbit/s (64B)": 407_600.0,
    "100BASE-T1": 11_250_000.0,
    "1000BASE-T1": 112_500_000.0,
}

# (相机数, 每相机对象数, 帧率 Hz)
WORKLOADS = {
    "W0 3x16 @10Hz": (3, 16, 10),
    "W1 3x20 @20Hz": (3, 20, 20),
    "W2 5x100 @30Hz": (5, 100, 30),
    "W3 8x200 @30Hz": (8, 200, 30),
    "W4 12x300 @30Hz": (12, 300, 30),
}

RECORD_BYTES = [32, 96, 192]

# 实测服务时间曲线（存在则覆盖线性假设）
_SVC = None
_SVC_A = A_S          # 实测的每消息固定成本（us -> s）；无实测时退回假设值
_BRACKET = None
_SVC_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "results", "service_model.json")
if os.path.exists(_SVC_PATH):
    with open(_SVC_PATH, encoding="utf-8") as _f:
        _d = json.load(_f)
    _SVC = (_d["curve_n"], _d["curve_us"])
    _SVC_A = float(_d["linear_le32"]["a_us"]) * 1e-6
    _BRACKET = _d.get("bracket")

# 若已跑过 nuscenes_trace.py，则把「真实驾驶」作为额外工作负载并入。
_TRACE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "results", "nuscenes_trace.json")
if os.path.exists(_TRACE):
    with open(_TRACE, encoding="utf-8") as _f:
        _o = json.load(_f)["overall"]
    WORKLOADS[f"R-mean 6x{_o['mean']:.1f} @30Hz"] = (6, _o["mean"], 30)
    WORKLOADS[f"R-p99  6x{_o['p99']:.0f} @30Hz"] = (6, _o["p99"], 30)
    WORKLOADS[f"R-max  6x{_o['max']:.0f} @30Hz"] = (6, _o["max"], 30)


def messages_per_s(w) -> float:
    n_cam, _, hz = w
    return n_cam * hz


def records_per_s(w) -> float:
    n_cam, n_obj, hz = w
    return n_cam * n_obj * hz


def payload_Bps(w, record_bytes: int) -> float:
    """每秒有效载荷字节数（记录 + 封装）。"""
    return records_per_s(w) * (record_bytes + ENVELOPE_B)


def link_utilization(link_Bps: float, w, record_bytes: int) -> float:
    return payload_Bps(w, record_bytes) / link_Bps


def message_service_s(n_obj: int, record_bytes: int) -> float:
    """单条 message 的接收端服务时间（秒）。有实测曲线时优先用插值。"""
    if _SVC is not None:
        xs, ys = _SVC
        if n_obj <= xs[0]:
            return ys[0] * 1e-6
        if n_obj >= xs[-1]:
            return ys[-1] * 1e-6
        for i in range(1, len(xs)):
            if n_obj <= xs[i]:
                x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
                return (y0 + (y1 - y0) * (n_obj - x0) / (x1 - x0)) * 1e-6
        return ys[-1] * 1e-6
    return A_S + (B0_S + B1_S * record_bytes) * n_obj


def receiver_load(w, record_bytes: int, cores: float = CORES) -> float:
    """接收端占用率 = 每秒 message 数 x 每 message 服务时间 / 可用核心。"""
    n_cam, n_obj, hz = w
    return (n_cam * hz) * message_service_s(n_obj, record_bytes) / cores


def frame_service_s(w, record_bytes: int) -> float:
    """单相机单帧的服务时间（用于和帧周期比较）。"""
    _, n_obj, _ = w
    return message_service_s(n_obj, record_bytes)


def frame_period_s(w) -> float:
    return 1.0 / w[2]


def _curve_interp(n_obj: float) -> float:
    """实测曲线的分段线性插值（秒）。末端不外推。"""
    if _SVC is None:
        return A_S + (B0_S + B1_S * 32) * n_obj
    xs, ys = _SVC
    if n_obj <= xs[0]:
        return ys[0] * 1e-6
    if n_obj >= xs[-1]:
        return ys[-1] * 1e-6
    for i in range(1, len(xs)):
        if n_obj <= xs[i]:
            x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
            return (y0 + (y1 - y0) * (n_obj - x0) / (x1 - x0)) * 1e-6
    return ys[-1] * 1e-6


def saturation_n(n_cam: float, hz: float, cores: float = CORES):
    """该相机数下、单核恰好饱和所需的每相机对象数（解 N*f*S(n)=C）。

    返回 None 表示在已测范围（n<=300）内不饱和。
    这是 E4/E13 的修复：旧版用线性解析式给"每相机 1255 个"，
    与实测曲线无关且与 A5 判决矛盾。
    """
    target = cores / (n_cam * hz)          # 允许的单条 message 服务时间 (s)
    if _SVC is None:
        per_obj = B0_S + B1_S * 32
        return max(0.0, (target - A_S) / per_obj) if per_obj > 0 else None
    xs, ys = _SVC
    if target >= ys[-1] * 1e-6:
        return None
    if target <= ys[0] * 1e-6:
        return float(xs[0])
    lo, hi = xs[0], xs[-1]
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if _curve_interp(mid) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def per_object_cost_threshold(w, cores: float = CORES) -> float:
    """使接收端恰好 binding 的**预算内平均每对象成本** c*（秒）。

    load = n_cam*hz*(a + avg*n) = cores  =>  avg* = (cores/(n_cam*hz) - a)/n
    注意 c* 是"允许的平均值"，可比量是实测的 S(n)/n，**不是**边际 dS/dn。
    a 用实测截距（E2 的修复）。
    """
    n_cam, n_obj, hz = w
    budget = cores / (n_cam * hz)
    return (budget - _SVC_A) / n_obj


def marginal_us(n: float) -> float:
    """实测边际成本 dS/dn（微秒/对象）。曲线末端用最后一段斜率，避免被 clamp 成 0。"""
    if _SVC is not None:
        xs, ys = _SVC
        if n >= xs[-1]:
            return (ys[-1] - ys[-2]) / (xs[-1] - xs[-2])
    return (message_service_s(n + 1, 32) - message_service_s(n, 32)) * 1e6


def build() -> dict:
    out = {"params": {"envelope_B": ENVELOPE_B, "A_s": A_S, "B0_s": B0_S,
                      "B1_s_per_B": B1_S, "cores": CORES},
           "links": {}, "workloads": {}, "frontier": {}}

    for wname, w in WORKLOADS.items():
        rec = {"n_cam": w[0], "n_obj": w[1], "hz": w[2],
               "messages_per_s": messages_per_s(w),
               "records_per_s": records_per_s(w),
               "frame_period_s": frame_period_s(w),
               "link_util": {}, "receiver": {}}

        for r in RECORD_BYTES:
            rec["link_util"][str(r)] = {
                lname: round(link_utilization(lbps, w, r), 4)
                for lname, lbps in LINKS.items()
            }
            rec["receiver"][str(r)] = {
                "payload_Bps": payload_Bps(w, r),
                "frame_service_s": frame_service_s(w, r),
                "frame_service_over_period": frame_service_s(w, r) / frame_period_s(w),
                "receiver_load": receiver_load(w, r),
                "average_us_per_obj": frame_service_s(w, r) / w[1] * 1e6,
                "saturation_n": saturation_n(w[0], w[2]),
            }
        out["workloads"][wname] = rec
        out["frontier"][wname] = {
            "c_star_us": per_object_cost_threshold(w) * 1e6,
            "c_star_us_by_cores": {str(c): per_object_cost_threshold(w, c) * 1e6
                                   for c in (0.5, 1.0, 2.0)},
            "frame_budget_ms": (CORES / (w[0] * w[2])) * 1e3,
        }

    # 联合 binding 判定
    joint = {}
    for wname, w in WORKLOADS.items():
        row = {}
        for r in RECORD_BYTES:
            link_binds = [lname for lname, lbps in LINKS.items()
                          if link_utilization(lbps, w, r) >= 1.0]
            recv_binds = receiver_load(w, r) >= 1.0
            l100 = link_utilization(LINKS["100BASE-T1"], w, r) >= 1.0
            if l100 and recv_binds:
                v100 = "both"
            elif l100:
                v100 = "link"
            elif recv_binds:
                v100 = "receiver"
            else:
                v100 = "neither"
            row[str(r)] = {"verdict_any_link": ("both" if (link_binds and recv_binds)
                                                 else "link" if link_binds
                                                 else "receiver" if recv_binds
                                                 else "neither"),
                           "verdict_100BASE_T1": v100,
                           "link_binds": link_binds,
                           "receiver_binds": recv_binds}
        joint[wname] = row
    out["joint"] = joint

    # 实现区间（E7）：三个编码/关联实现的接收端占用
    if _BRACKET:
        br = {}
        for v, cur in _BRACKET["curves"].items():
            cn, cu = cur["n"], cur["us"]
            rows = {}
            for wname, w in WORKLOADS.items():
                n_cam, n_obj, hz = w
                if n_obj <= cn[0]:
                    s = cu[0]
                elif n_obj >= cn[-1]:
                    s = cu[-1]
                else:
                    s = None
                    for i in range(1, len(cn)):
                        if n_obj <= cn[i]:
                            s = cu[i-1] + (cu[i]-cu[i-1]) * (n_obj-cn[i-1]) / (cn[i]-cn[i-1])
                            break
                rows[wname] = {"S_us": s, "receiver_load": n_cam * hz * s * 1e-6 / CORES}
            br[v] = rows
        out["bracket"] = {"variants": list(_BRACKET["curves"]),
                          "exponent_ge32": _BRACKET["exponent_ge32"],
                          "spread_at_n": _BRACKET["spread_at_n"],
                          "loads": br}
    return out


def to_markdown(d: dict) -> str:
    L = []
    L.append("### 表 A1 链路利用率（记录 32 B）\n")
    hdr = "| workload | records/s | payload | " + " | ".join(LINKS) + " |"
    L.append(hdr)
    L.append("|---|---|---|" + "---|" * len(LINKS))
    for wname, rec in d["workloads"].items():
        u = rec["link_util"]["32"]
        cells = " | ".join(f"{u[k]*100:.0f}%" for k in LINKS)
        L.append(f"| {wname} | {rec['records_per_s']:.0f} | "
                 f"{rec['receiver']['32']['payload_Bps']/1000:.1f} kB/s | {cells} |")

    L.append("\n### 表 A2 记录长度敏感性（100BASE-T1 与 1000BASE-T1）\n")
    L.append("| workload | 32 B | 96 B | 192 B |")
    L.append("|---|---|---|---|")
    for wname, rec in d["workloads"].items():
        cells = " | ".join(f"{rec['link_util'][str(r)]['100BASE-T1']*100:.0f}%" for r in RECORD_BYTES)
        L.append(f"| {wname} | {cells} |")

    L.append("\n### 表 A3 接收端可行性（1 核；主曲线 = json_greedy）\n")
    L.append("> 三列 load 相同是模型设定而非笔误：实测 S(n) 在固定 38 B 记录下测得，"
             "本模型不让接收端成本随记录长度变化；记录长度只影响链路（A1/A2）。\n")
    L.append("| workload | S_frame(32B) | S/T | load(32B) | load(96B) | load(192B) | 饱和 n*（实测曲线） |")
    L.append("|---|---|---|---|---|---|---|")
    for wname, rec in d["workloads"].items():
        r32, r96, r192 = (rec["receiver"][str(r)] for r in RECORD_BYTES)
        nsat = r32["saturation_n"]
        nstr = ">300（未测区间）" if nsat is None else f"{nsat:.0f}"
        L.append(f"| {wname} | {r32['frame_service_s']*1e3:.2f} ms | "
                 f"{r32['frame_service_over_period']:.2f} | "
                 f"{r32['receiver_load']:.2f} | {r96['receiver_load']:.2f} | "
                 f"{r192['receiver_load']:.2f} | {nstr} |")

    L.append("\n### 表 A4 联合 binding 判决（只针对 100BASE-T1 与接收端，二者取先到者；接收端列 = 主曲线）\n")
    L.append("| workload | 32 B | 96 B | 192 B |")
    L.append("|---|---|---|---|")
    for wname in WORKLOADS:
        cells = " | ".join(d["joint"][wname][str(r)]["verdict_100BASE_T1"] for r in RECORD_BYTES)
        L.append(f"| {wname} | {cells} |")

    L.append("\n### 表 A5 预算均值阈值 c* 与实测均值 S(n)/n（1 核；占用列为主曲线 json_greedy）\n")
    L.append("| workload | 每帧预算 | 预算均值 c* | **实测 S(n)/n** | 主曲线占用 | 判决（三实现） | 边际 dS/dn（仅参考） |")
    L.append("|---|---|---|---|---|---|---|")
    for wname, fr in d["frontier"].items():
        w = WORKLOADS[wname]
        n = w[1]
        marg = marginal_us(n)
        occ = receiver_load(w, 32)
        avg = message_service_s(n, 32) / n * 1e6
        cstar = fr["c_star_us"]
        # 判决按**三实现谱**给出，而不是按主曲线的单一占用。
        # （2026-11-29 修订：W3 在三实现下分别为 86/67/22%，均未达饱和，
        #   "at the boundary" 一词会把它误读成单实现结论，已删除。）
        if d.get("bracket"):
            vals = [rec[wname]["receiver_load"] for rec in d["bracket"]["loads"].values()]
            lo, hi = min(vals), max(vals)
            spread = f"{lo*100:.0f}–{hi*100:.0f}%"
            if lo >= 1.0:
                verdict = f"binding ({spread})"
            elif hi >= 1.0:
                verdict = f"verdict depends on implementation ({spread})"
            elif hi >= 0.5:
                verdict = f"no bind ({spread})"
            else:
                verdict = "slack"
        else:
            verdict = "binding" if occ >= 1.0 else "slack"
        L.append(f"| {wname} | {fr['frame_budget_ms']:.2f} ms | {cstar:.1f} us | "
                 f"{avg:.2f} us | {occ*100:.0f}% | **{verdict}** | {marg:.1f} us |")
    L.append("\n> c* 仍是模型量（每帧预算除以对象数），S(n)/n 是实测均值；两者可比，"
             "但只有前者随核心数平移。判决列用三实现谱，避免把单实现占用读成普遍结论。\n")

    if d.get("bracket"):
        L.append("\n### 表 A7 三实现的接收端占用（1 核；E7 的实现区间）\n")
        vs = d["bracket"]["variants"]
        L.append("| workload | " + " | ".join(f"{v} 占用" for v in vs) + " | 判决跨度 |")
        L.append("|---|" + "---|" * len(vs) + "---|")
        for wname in WORKLOADS:
            cells = [d["bracket"]["loads"][v][wname]["receiver_load"] for v in vs]
            lo, hi = min(cells), max(cells)
            span = "binding↔可行" if lo < 1.0 <= hi else ("均 binding" if lo >= 1.0 else "均可行")
            L.append(f"| {wname} | " + " | ".join(f"{c*100:.0f}%" for c in cells)
                     + f" | {span} |")
        L.append("\n> 指数（n≥32）：" + "，".join(
            f"{v} k={d['bracket']['exponent_ge32'][v]:.2f}"
            for v in vs) + "；实现间成本比：" + "，".join(
            f"n={n} {v['ratio']:.1f}×" for n, v in d["bracket"]["spread_at_n"].items())
            + "。→ 指数本身随实现变化，不得当作算法复杂度。")

    L.append("\n### 表 A6 核心数敏感性：c* 随可用核心数变化（us）\n")
    L.append("| workload | 0.5 核 | 1 核 | 2 核 |")
    L.append("|---|---|---|---|")
    for wname, fr in d["frontier"].items():
        b = fr["c_star_us_by_cores"]
        L.append(f"| {wname} | {b['0.5']:.1f} | {b['1.0']:.1f} | {b['2.0']:.1f} |")
    return "\n".join(L)


def main() -> None:
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    d = build()
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "capacity_map.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
    md = to_markdown(d)
    with open(os.path.join(out_dir, "capacity_map.md"), "w", encoding="utf-8") as f:
        f.write(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
