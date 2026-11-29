"""apply_arm_replication.py — 把 ARM64 复现写进 §3.3 / §4.2 / §6。

数据：results/arm_vs_amd64.json（8/8 排序保持，比值 0.821-1.733）。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = [ROOT / "paper" / "MANUSCRIPT.md", ROOT / "paper" / "03-methods.md",
         ROOT / "paper" / "04-results.md", ROOT / "paper" / "06-limitations.md"]

PROTO_OLD = ("and three sessions are run with 15 s of cooling between them. All measurements are on one "
             "AMD64 host (24 logical cores, Python 3.12.15, NumPy 2.5.2).")
PROTO_NEW = ("and three sessions are run with a cooling interval between them. The primary measurements are "
             "on one AMD64 host (24 logical cores, Python 3.12.15, NumPy 2.5.2); §4.2 reports a replication "
             "on a 4-vCPU ARM64 host (Neoverse-N2, Python 3.12.3, same NumPy 2.5.2), run with a 15 s "
             "cooling interval and the same per-session job order.")

SECOND_ARCH = (
    "**Second architecture.** The same script, the same protocol and the same NumPy version (2.5.2) were "
    "re-run on a 4-vCPU ARM64 cloud instance (Neoverse-N2 at 3.0 GHz, CPython 3.12.3) to test whether the "
    "curve is an artefact of the x86 host. The **rank order of the three implementations is identical at all "
    "eight measured sizes**: `bin_grid` is the cheapest at $n = 1$ and from $n = 64$ upward, the greedy pair "
    "is cheaper in between, and `json_greedy` is the most expensive everywhere. Every ARM/AMD64 ratio falls "
    "between **0.82× and 1.73×**, and the deviation is not random: ARM is 6–18% faster for $n \\le 32$ and "
    "12–73% slower for the two greedy variants from $n = 64$ upward, while `bin_grid` stays at 0.90–0.94× "
    "across the whole range. Two consequences follow. The *ordering* — and therefore every verdict in this "
    "paper that depends on which implementation is cheaper — is not an x86 artefact. The *magnitude* of the "
    "bracket is: the 2.44–4.29× envelope of Table 4.1 is a property of a host, not a fixed property of the "
    "code, and at $n = 128$ the greedy variant is 1.73× slower on ARM than on x86. The replication also "
    "localises the one large cross-session outlier of §3.3: `bin_greedy` at $n = 1$ varies by 38.9% across "
    "sessions on AMD64 but by 0.92% on ARM, which supports reading that outlier as host noise at the "
    "smallest message rather than as instability of the code path."
)

LIM_OLD = ("**The receiver costs are three Python implementations on one host.** All measurements come from "
           "one AMD64 machine, one CPython 3.12.15, one NumPy 2.5.2, with the process pinned to a core and "
           "raised to high priority. They are not a cross-platform result, and they are not a bound in either "
           "direction for any other implementation:")
LIM_NEW = ("**The receiver costs are three Python implementations on two server-class hosts, neither of them "
           "an embedded target.** The primary measurements come from one AMD64 machine (CPython 3.12.15) and "
           "the replication of §4.2 from a 4-vCPU ARM64 cloud instance (Neoverse-N2, CPython 3.12.3), both "
           "with NumPy 2.5.2, the process pinned to a core and raised to high priority. The two hosts agree on "
           "the ranking of the three implementations at every measured size and on the cost scale to within "
           "0.82–1.73×, but two server CPUs are not an automotive SoC, and they are not a bound in either "
           "direction for any other implementation:")


def main() -> None:
    hits = {"proto": 0, "arch": 0, "lim": 0}
    for path in FILES:
        if not path.exists():
            continue
        t = path.read_text(encoding="utf-8")
        n0 = t

        if PROTO_OLD in t:
            t = t.replace(PROTO_OLD, PROTO_NEW)
            hits["proto"] += 1

        anchor = "(Fig. 5(a))."
        if "**Second architecture.**" not in t and anchor in t:
            t = t.replace(anchor, anchor + "\n\n" + SECOND_ARCH, 1)
            hits["arch"] += 1

        if LIM_OLD in t:
            t = t.replace(LIM_OLD, LIM_NEW)
            hits["lim"] += 1

        if t != n0:
            path.write_text(t, encoding="utf-8")
    print(hits)
    if 0 in hits.values():
        raise SystemExit("ABORT: one of the three edits did not apply")


if __name__ == "__main__":
    main()
