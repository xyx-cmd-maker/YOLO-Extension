"""microbench_receiver_c.py -- driver for the compiled (C) receiver arm.

Runs the *same* protocol as analysis/microbench_receiver_v2.py on the C
implementation in analysis/cbench_receiver.c, so that

    S_c(n)      compiled binary codec + compiled greedy association
    S_bin(n)    Python binary codec + numpy/Python greedy association

differ only in language, not in algorithm or inputs.  The `--check` mode proves
that claim before any timing is reported: the match sets and the final track
states are compared against the pure-Python arm, bit for bit.

Usage
    gcc -O2 -ffp-contract=off -fPIC -shared -o analysis/libcbench.so analysis/cbench_receiver.c
    python analysis/microbench_receiver_c.py --check
    python analysis/microbench_receiver_c.py --pilot
    python analysis/microbench_receiver_c.py --sessions 3 --reps 800 --cool 15 \
        --ref results/rdk_s100p_microbench_v2.json --json results/cbench_rdk_s100p.json
"""

from __future__ import annotations

import ctypes
import json
import os
import platform
import random
import statistics
import sys
import time

import numpy as np

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from microbench_receiver_v2 import (  # noqa: E402
    OBJECT_SIZES, WARMUP, DT, make_arrays, decode_bin, assoc_greedy, update,
    pin_and_boost,
)

U64 = ctypes.POINTER(ctypes.c_uint64)
F64 = ctypes.POINTER(ctypes.c_double)
U8 = ctypes.POINTER(ctypes.c_ubyte)
I32 = ctypes.POINTER(ctypes.c_int)


def load_lib(path: str):
    lib = ctypes.CDLL(path)
    lib.cbench.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, U8, F64, U64, F64]
    lib.cbench.restype = ctypes.c_int
    lib.cbench_matches.argtypes = [ctypes.c_int, F64, U8, I32, I32, F64]
    lib.cbench_matches.restype = ctypes.c_int
    return lib


def cast_u8(buf: bytes) -> np.ndarray:
    return np.frombuffer(buf, dtype=np.uint8)


def make_tracks(n: int, seed: int) -> np.ndarray:
    """The same initial track state the Python arm builds from random.Random(seed)."""
    rp = random.Random(seed)
    return np.asarray([[rp.uniform(-50, 50), rp.uniform(-20, 20), 0.0, 0.0, 1.0]
                       for _ in range(n)], dtype=np.float64)


def run_c(lib, n: int, payload: bytes, tracks0: np.ndarray, reps: int, warmup: int):
    buf = cast_u8(payload)
    out_ns = np.zeros(reps, dtype=np.uint64)
    trk_out = np.zeros(5 * n, dtype=np.float64)
    rc = lib.cbench(n, reps, warmup,
                    buf.ctypes.data_as(U8),
                    tracks0.reshape(-1).ctypes.data_as(F64),
                    out_ns.ctypes.data_as(U64),
                    trk_out.ctypes.data_as(F64))
    if rc != 0:
        raise RuntimeError(f"cbench returned {rc}")
    return out_ns, trk_out.reshape(n, 5)


def summarise(ns: np.ndarray, n_object: int) -> dict:
    ts = sorted(int(x) for x in ns)
    med = statistics.median(ts) / 1000.0
    return {"n": n_object, "median_us": med,
            "p99_us": ts[int(0.99 * (len(ts) - 1))] / 1000.0,
            "us_per_object": med / n_object}


def check(lib) -> bool:
    """Bit-exact equivalence against the pure-Python bin_greedy arm."""
    ok = True
    print("### equivalence check: C arm vs pure-Python bin_greedy arm")
    print()
    print("| n | matches py/C | pairs identical | total cost rel.diff | "
          "final track state identical |")
    print("|---|---|---|---|---|")
    for n in OBJECT_SIZES:
        rec0 = make_arrays(n, np.random.default_rng(17 + n))
        payload = rec0.tobytes()
        tracks0 = make_tracks(n, 17 + n)

        # (a) one step: match set and total matched cost
        recs = decode_bin(payload)
        m_py, _ = assoc_greedy([list(map(float, r)) for r in tracks0], recs)
        cost_py = sum((tracks0[ti, 0] - recs[di][0]) ** 2 +
                      (tracks0[ti, 1] - recs[di][1]) ** 2 for ti, di in m_py)

        buf = cast_u8(payload)
        ti_c = np.zeros(n, dtype=np.int32)
        di_c = np.zeros(n, dtype=np.int32)
        cost_c = ctypes.c_double(0.0)
        nm = lib.cbench_matches(n,
                                tracks0.reshape(-1).ctypes.data_as(F64),
                                buf.ctypes.data_as(U8),
                                ti_c.ctypes.data_as(I32), di_c.ctypes.data_as(I32),
                                ctypes.byref(cost_c))
        pairs_py = sorted(m_py)
        pairs_c = sorted(zip(ti_c[:nm].tolist(), di_c[:nm].tolist()))
        pairs_same = pairs_py == pairs_c
        ncount_same = len(m_py) == nm
        rel = abs(cost_c.value - cost_py) / max(abs(cost_py), 1e-12)

        # (b) fifty warm-up steps plus one: final state must agree bit for bit
        tracks_py = [list(map(float, r)) for r in tracks0]
        for _ in range(WARMUP + 1):
            r_ = decode_bin(payload)
            mm, uu = assoc_greedy(tracks_py, r_)
            tracks_py = update(tracks_py, r_, mm, uu)[:n]
        _, trk_c = run_c(lib, n, payload, tracks0, reps=1, warmup=WARMUP)
        state_same = bool(np.array_equal(np.asarray(tracks_py, dtype=np.float64), trk_c))

        good = pairs_same and ncount_same and rel < 1e-12 and state_same
        ok = ok and good
        print(f"| {n} | {len(m_py)} / {nm} | {'yes' if pairs_same else 'NO'} | "
              f"{rel:.1e} | {'yes' if state_same else 'NO'} |")
    print()
    print("equivalence:", "PASS" if ok else "FAIL")
    return ok


def main() -> None:
    reps, sessions, cool = 800, 3, 3.0
    out_path, ref_path, pin, do_check = None, None, True, False
    lib_path = os.path.join(HERE, "libcbench.so")
    a = sys.argv
    if "--reps" in a:
        reps = int(a[a.index("--reps") + 1])
    if "--sessions" in a:
        sessions = int(a[a.index("--sessions") + 1])
    if "--cool" in a:
        cool = float(a[a.index("--cool") + 1])
    if "--json" in a:
        out_path = a[a.index("--json") + 1]
    if "--ref" in a:
        ref_path = a[a.index("--ref") + 1]
    if "--lib" in a:
        lib_path = a[a.index("--lib") + 1]
    if "--pilot" in a:
        reps, sessions, cool = 200, 1, 0.0
    if "--no-pin" in a:
        pin = False
    if "--check" in a:
        do_check = True

    if not os.path.exists(lib_path):
        sys.exit(f"missing {lib_path}; build it with:\n"
                 f"  gcc -O2 -fPIC -shared -o {lib_path} {os.path.join(HERE, 'cbench_receiver.c')}")
    lib = load_lib(lib_path)

    if do_check:
        sys.exit(0 if check(lib) else 1)

    pinned = pin_and_boost() if pin else False
    info = {"variant": "c_bin_greedy", "platform": platform.platform(),
            "processor": platform.processor(), "machine": platform.machine(),
            "python": platform.python_version(), "numpy": np.__version__,
            "cpu_count": os.cpu_count(), "reps": reps, "sessions": sessions,
            "pinned": pinned, "record_bytes_binary": int(DT.itemsize),
            "warmup": WARMUP, "compiler": os.environ.get("CC_NOTE", "gcc -O2 -fPIC -shared")}

    all_rows = []
    for s in range(sessions):
        jobs = list(OBJECT_SIZES)
        random.Random(1000 + s).shuffle(jobs)
        if cool and s:
            time.sleep(cool)
        for n in jobs:
            rec0 = make_arrays(n, np.random.default_rng(17 + n))
            payload = rec0.tobytes()
            tracks0 = make_tracks(n, 17 + n)
            ns, _ = run_c(lib, n, payload, tracks0, reps, WARMUP)
            r = summarise(ns, n)
            r.update({"variant": "c_bin_greedy", "session": s})
            all_rows.append(r)
            print(f"  s{s} c_bin_greedy n={n:3d}  {r['median_us']:9.3f} us  "
                  f"({r['us_per_object']:6.3f} us/obj)", flush=True)

    agg = {}
    for n in OBJECT_SIZES:
        vals = [r["median_us"] for r in all_rows if r["n"] == n]
        agg[f"c_bin_greedy|{n}"] = {
            "median_us": statistics.median(vals), "min_us": min(vals), "max_us": max(vals),
            "spread_pct": (100.0 * (max(vals) - min(vals)) / statistics.median(vals))
                          if len(vals) > 1 else 0.0}

    ref = None
    if ref_path:
        with open(ref_path, encoding="utf-8") as f:
            ref = json.load(f)["agg"]

    print()
    print("### compiled arm vs pure-Python bin_greedy arm (median of sessions, us)")
    print()
    if ref:
        print("| n | C bin_greedy | Python bin_greedy | speedup | Python json | C / Python json |")
        print("|---|---|---|---|---|---|")
    else:
        print("| n | C bin_greedy | us/obj |")
        print("|---|---|---|")
    for n in OBJECT_SIZES:
        c = agg[f"c_bin_greedy|{n}"]["median_us"]
        if ref:
            b = ref[f"bin_greedy|{n}"]["median_us"]
            j = ref[f"json_greedy|{n}"]["median_us"]
            print(f"| {n} | {c:.3f} | {b:.1f} | {b/c:.2f}x | {j:.1f} | {j/c:.2f}x |")
        else:
            print(f"| {n} | {c:.3f} | {c/n:.3f} |")

    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"info": info, "rows": all_rows, "agg": agg}, f,
                      indent=2, ensure_ascii=False)
        print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
