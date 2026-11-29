"""extract_pdf_doi.py — 从 MDPI 正式 PDF 里抽 DOI / 卷期 / 页码。

只用标准库（zlib），不装任何包。输出若干候选字符串供人工确认。
"""

from __future__ import annotations

import re
import sys
import zlib
from pathlib import Path

PDF = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    r"D:\Deepseek Harness\profile\个人作品集\journal of imaging"
    r"\Fixed-Budget Reallocation in YOLO Detection An Oracle Diagnostic of Worst-Image.pdf")


def streams(data: bytes):
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        raw = m.group(1)
        try:
            yield zlib.decompress(raw)
        except Exception:
            continue


def literals(buf: bytes) -> str:
    out = []
    for m in re.finditer(rb"\((?:\\.|[^\\()])*\)", buf):
        s = m.group(0)[1:-1]
        s = s.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
        out.append(s.decode("latin-1", "replace"))
    return " ".join(out)


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if not PDF.exists():
        raise SystemExit(f"missing: {PDF}")
    data = PDF.read_bytes()
    print(f"file: {PDF.name}  {len(data)} bytes")

    text = " ".join(literals(s) for s in streams(data))
    text = re.sub(r"\s+", " ", text)
    print(f"extracted chars: {len(text)}")

    for pat, label in [(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", "DOI"),
                       (r"J\.\s*Imaging\s*20\d\d,\s*\d+,\s*\d+", "citation"),
                       (r"https?://doi\.org/\S+", "doi-url")]:
        hits = sorted(set(re.findall(pat, text)))
        print(f"\n{label}: {len(hits)}")
        for h in hits[:8]:
            print("  ", h)


if __name__ == "__main__":
    main()
