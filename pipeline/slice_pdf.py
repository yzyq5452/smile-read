# -*- coding: utf-8 -*-
"""
pipeline/slice_pdf.py
Pure physical PDF page slicer for StarRead textbook rescanning.

Splits a textbook PDF into small page-range PDFs under `pipeline/work/pdf_slices/<slug>/`
using PyMuPDF `insert_pdf` ONLY (never extracts text).

Usage:
  py pipeline/slice_pdf.py 1a --chunk 15
  py pipeline/slice_pdf.py 1a --ranges 1-15 16-30
  py pipeline/slice_pdf.py 1a --clean
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import pymupdf

try:
    from pipeline.common import ROOT_DIR, SLUG_TO_VOLUME, WORK_DIR
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from pipeline.common import ROOT_DIR, SLUG_TO_VOLUME, WORK_DIR

PDF_DIR = ROOT_DIR / "人教版1-9年级语文电子书"
SLICES_ROOT = WORK_DIR / "pdf_slices"


def resolve_pdf_path(slug: str) -> Path:
    if slug not in SLUG_TO_VOLUME:
        raise ValueError(f"未知册次 slug: {slug!r}，可选: {', '.join(SLUG_TO_VOLUME)}")
    vol_name = SLUG_TO_VOLUME[slug]
    pdf_path = PDF_DIR / f"义务教育教科书·语文{vol_name}.pdf"
    if not pdf_path.exists():
        raise FileNotFoundError(f"未找到教材 PDF: {pdf_path}")
    return pdf_path


def parse_range_token(token: str, total_pages: int) -> tuple[int, int]:
    part = token.strip()
    if "-" in part:
        pieces = part.split("-", 1)
        start = int(pieces[0])
        end = int(pieces[1])
    else:
        start = int(part)
        end = start
    if start < 1 or end < start or end > total_pages:
        raise ValueError(f"页码范围非法: {token!r}（全书共 {total_pages} 页）")
    return start, end


def slice_pdf(slug: str, chunk: int, ranges: list[str] | None, clean: bool) -> None:
    out_dir = SLICES_ROOT / slug
    if clean:
        if out_dir.exists():
            shutil.rmtree(out_dir)
            print(f"[CLEAN] 已清理临时切片目录: {out_dir}")
        else:
            print(f"[CLEAN] 目录不存在，无需清理: {out_dir}")
        return

    pdf_path = resolve_pdf_path(slug)
    src_doc = pymupdf.open(str(pdf_path))
    try:
        total_pages = len(src_doc)
        if ranges:
            page_ranges = [parse_range_token(tok, total_pages) for tok in ranges]
        else:
            if chunk < 1:
                raise ValueError("--chunk 必须 >= 1")
            if out_dir.exists():
                shutil.rmtree(out_dir)
            page_ranges = [
                (s, min(s + chunk - 1, total_pages))
                for s in range(1, total_pages + 1, chunk)
            ]

        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"[SLICE] {slug} ({SLUG_TO_VOLUME[slug]}) | 源文件: {pdf_path.name} | 共 {total_pages} 页")
        for start, end in page_ranges:
            slice_doc = pymupdf.open()
            try:
                slice_doc.insert_pdf(src_doc, from_page=start - 1, to_page=end - 1)
                out_path = out_dir / f"p{start:03d}-{end:03d}.pdf"
                slice_doc.save(str(out_path))
                size_kb = out_path.stat().st_size / 1024.0
                print(f"  - p{start:03d}-{end:03d}.pdf (第 {start}-{end} 页, {size_kb:.1f} KB) -> {out_path}")
            finally:
                slice_doc.close()
    finally:
        src_doc.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Pure physical PDF page slicer for StarRead")
    parser.add_argument("slug", choices=list(SLUG_TO_VOLUME.keys()), help="Volume slug (e.g. 1a..9b)")
    parser.add_argument("--chunk", type=int, default=15, help="Pages per slice when --ranges is omitted")
    parser.add_argument("--ranges", nargs="+", help="Explicit 1-based page ranges, e.g. 1-15 16-30 or 42")
    parser.add_argument("--clean", action="store_true", help="Remove temporary PDF slices for this volume")
    args = parser.parse_args()

    try:
        slice_pdf(args.slug, args.chunk, args.ranges, args.clean)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
