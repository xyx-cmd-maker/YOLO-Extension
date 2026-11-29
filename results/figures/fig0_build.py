"""Helper: rebuild fig0 (drawio + pdf + png) and stamp the PNG at 600 dpi.

    python _fig0_build.py
"""
import os
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DRAWIO = r"C:\Program Files\draw.io\draw.io.exe"
PY = sys.executable
PNG = os.path.join(HERE, "fig0_system_model.png")


def run(*args):
    print("+", " ".join(args))
    r = subprocess.run(args, cwd=HERE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print(r.stdout.strip())
    if r.returncode:
        print(r.stderr.strip())
        raise SystemExit(f"failed: {args[0]} rc={r.returncode}")


def main():
    run(PY, "fig0_system_model.py", "fig0_system_model.drawio")
    run(DRAWIO, "-x", "-f", "pdf", "-o", "fig0_system_model.pdf",
        "fig0_system_model.drawio")
    run(DRAWIO, "-x", "-f", "png", "--width", "2100", "-o",
        "fig0_system_model.png", "fig0_system_model.drawio")

    # draw.io writes no pHYs chunk: stamp the 600 dpi grid the pixels encode
    im = Image.open(PNG)
    im.save(PNG, dpi=(600, 600))
    print("png %dx%d px  ->  %.2f x %.2f in at 600 dpi"
          % (im.size[0], im.size[1], im.size[0] / 600, im.size[1] / 600))

    for name in ("fig0_system_model.drawio", "fig0_system_model.pdf",
                 "fig0_system_model.png"):
        print("%-28s %8d B" % (name, os.path.getsize(os.path.join(HERE, name))))


if __name__ == "__main__":
    main()
