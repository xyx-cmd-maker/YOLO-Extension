# -*- coding: utf-8 -*-
"""handoff_verify.py -- independent cold-start verification of the sealed handoff.

Two clean environments, both outside the repository:
  A) the package directory copied byte-for-byte (copy2 keeps mtimes);
  B) the ZIP archive extracted (ZIP stores mtimes at 2 s granularity).

Each environment runs the two gates that must pass from a clean start. The point of
B) is that a reader may only have the archive; if the mtime-sensitivity of
check_manifest.py shows up there, that is a real finding and is reported, not hidden.

    python analysis/handoff_verify.py [package_dir]
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(r"D:\Deepseek Harness\yolo\yolo26-detection\yolo26-detection扩展")


def newest_package() -> Path:
    """The highest-numbered sealed package, so the default cannot go stale.

    The default used to be a literal HANDOFF-06; by Round 38 the archive was
    eighteen packages newer and a bare `python analysis/handoff_verify.py`
    still verified that old one and printed PASS.
    """
    def number(p: Path) -> int:
        try:
            return int(p.name.split("-")[1])
        except (IndexError, ValueError):
            return -1

    packages = [p for p in (ROOT / "codex").glob("HANDOFF-*") if p.is_dir()]
    if not packages:
        raise SystemExit(f"no sealed package under {ROOT / 'codex'}")
    return max(packages, key=number)


PKG = Path(sys.argv[1]) if len(sys.argv) > 1 else newest_package()
ZIP = PKG.with_suffix(".zip")
PY = sys.executable
GATES = [("check_manifest", "analysis/check_manifest.py"), ("citation_gate", "analysis/citation_gate.py")]


def run_gates(where: Path, tag: str) -> dict:
    out = {"tag": tag, "dir": str(where), "gates": {}}
    for name, script in GATES:
        t0 = time.time()
        r = subprocess.run([PY, script], cwd=where, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=3600)
        stdout = r.stdout or ""
        tail = [ln for ln in stdout.strip().splitlines() if ln.strip()][-2:]
        out["gates"][name] = {
            "returncode": r.returncode,
            "seconds": round(time.time() - t0, 1),
            "tail": tail,
            "pass": r.returncode == 0,
        }
        print(f"  [{tag}] {name}: rc={r.returncode} ({out['gates'][name]['seconds']}s) :: "
              + " | ".join(tail)[:160])
    return out


def main() -> int:
    print(f"package: {PKG}  exists={PKG.exists()}")
    print(f"archive: {ZIP}  exists={ZIP.exists()}")
    results = {"package": str(PKG), "archive": str(ZIP), "runs": []}

    tmp_a = Path(tempfile.mkdtemp(prefix="dsh-cold-A-"))
    dst_a = tmp_a / PKG.name
    shutil.copytree(PKG, dst_a, copy_function=shutil.copy2)
    results["runs"].append(run_gates(dst_a, "copy2"))

    if ZIP.exists():
        tmp_b = Path(tempfile.mkdtemp(prefix="dsh-cold-B-"))
        with zipfile.ZipFile(ZIP) as zf:
            zf.extractall(tmp_b)
        dst_b = tmp_b / PKG.name
        results["runs"].append(run_gates(dst_b, "zip"))
    else:
        print("no archive to extract")

    ok = all(g["pass"] for run in results["runs"] for g in run["gates"].values())
    results["all_pass"] = ok
    out_path = ROOT / "audit" / "handoff-task20-verify.json"
    out_path.write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(f"wrote {out_path}")
    print("RESULT:", "PASS" if ok else "FAIL")
    for run in results["runs"]:
        for name, g in run["gates"].items():
            print(f"  {run['tag']:6s} {name:16s} {'PASS' if g['pass'] else 'FAIL'}  rc={g['returncode']}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
