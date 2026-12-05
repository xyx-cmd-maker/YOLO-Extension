"""Rebuild fig1_system (drawio + pdf + png) and stamp the PNG at 300 dpi.

    python _build.py
"""
import os
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DRAWIO = r"C:\Program Files\draw.io\draw.io.exe"
PY = sys.executable
PNG = os.path.join(HERE, "fig1_system.png")
WIDTH_PX = 2148                      # 7.16 in x 300 dpi


def run(*args):
    print("+", " ".join(args))
    r = subprocess.run(args, cwd=HERE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (r.stdout or "").strip()
    if out:
        print(out)
    if r.returncode:
        print((r.stderr or "").strip())
        raise SystemExit(f"failed: {args[0]} rc={r.returncode}")


def main():
    run(PY, "fig1_system.py", "fig1_system.drawio")
    run(DRAWIO, "-x", "-f", "pdf", "-o", "fig1_system.pdf",
        "fig1_system.drawio")
    run(DRAWIO, "-x", "-f", "png", "--width", str(WIDTH_PX), "-o",
        "fig1_system.png", "fig1_system.drawio")

    im = Image.open(PNG)
    im.save(PNG, dpi=(300, 300))
    print("png %dx%d px  ->  %.3f x %.3f in at 300 dpi"
          % (im.size[0], im.size[1], im.size[0] / 300, im.size[1] / 300))

    for name in ("fig1_system.drawio", "fig1_system.pdf", "fig1_system.png"):
        print("%-22s %8d B" % (name, os.path.getsize(os.path.join(HERE, name))))


if __name__ == "__main__":
    main()
