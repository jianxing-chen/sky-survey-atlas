#!/usr/bin/env python3
"""Extract text from untrusted PDFs. Run ONLY via `python3 -I` with file paths as arguments.

Writes clean single/double-column text per page plus raw full-page text appendix for wide tables.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import fitz

CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f]")


def clean(s: str) -> str:
    return CTRL_RE.sub("", s)


def page_is_two_col(page: fitz.Page) -> bool:
    w = page.rect.width
    blocks = [b for b in page.get_text("blocks") if b[6] == 0 and (b[4] or "").strip()]
    if not blocks:
        return False
    narrow = sum(1 for b in blocks if (b[2] - b[0]) < 0.47 * w)
    return narrow / len(blocks) >= 0.65 and len(blocks) >= 8


def main() -> int:
    pdf_path = Path(sys.argv[1]).resolve()
    out_txt = Path(sys.argv[2]).resolve()
    out_txt.parent.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(str(pdf_path))
    col_pages = []
    full_pages = []
    n_two_col = 0
    for i, page in enumerate(doc, start=1):
        w, h = page.rect.width, page.rect.height
        full = clean(page.get_text("text", sort=True))
        full_pages.append(f"\n=== RAW PAGE {i} ===\n{full}")
        if page_is_two_col(page):
            n_two_col += 1
            left = clean(page.get_text("text", clip=fitz.Rect(0, 0, w * 0.5 + 2, h)))
            right = clean(page.get_text("text", clip=fitz.Rect(w * 0.5 - 2, 0, w, h)))
            col_pages.append(f"\n=== PAGE {i} (LEFT) ===\n{left}\n=== PAGE {i} (RIGHT) ===\n{right}")
        else:
            col_pages.append(f"\n=== PAGE {i} ===\n{full}")

    header = f"PDF: {pdf_path}\nPages: {len(doc)}, two-column pages: {n_two_col}\n"
    out_txt.write_text(header + "".join(col_pages) + "\n\n" + "=" * 60 + "\nRAW FULL PAGES APPENDIX (for wide tables)\n" + "".join(full_pages), encoding="utf-8")
    doc.close()
    print(f"{pdf_path.parent.name}: pages extracted, text bytes -> {out_txt} ({out_txt.stat().st_size} bytes)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
