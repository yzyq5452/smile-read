# -*- coding: utf-8 -*-
"""
Shared utilities for the StarRead segmentation & TTS pipeline.
"""
import json
import os
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

ROOT_DIR = Path(__file__).resolve().parent.parent
PIPELINE_DIR = ROOT_DIR / "pipeline"
SEG_DIR = PIPELINE_DIR / "seg"
WORK_DIR = PIPELINE_DIR / "work"
BACKUP_DIR = PIPELINE_DIR / "backup"

STARREAD_DATA_DIR = ROOT_DIR / "starread_data"
CORPUS_JS_PATH = STARREAD_DATA_DIR / "corpus.js"
SEGMENTS_JS_PATH = STARREAD_DATA_DIR / "segments.js"

SLUG_TO_VOLUME = {
    "1a": "一年级上册",
    "1b": "一年级下册",
    "2a": "二年级上册",
    "2b": "二年级下册",
    "3a": "三年级上册",
    "3b": "三年级下册",
    "4a": "四年级上册",
    "4b": "四年级下册",
    "5a": "五年级上册",
    "5b": "五年级下册",
    "6a": "六年级上册",
    "6b": "六年级下册",
    "7a": "七年级上册",
    "7b": "七年级下册",
    "8a": "八年级上册",
    "8b": "八年级下册",
    "9a": "九年级上册",
    "9b": "九年级下册",
}

VOLUME_TO_SLUG = {v: k for k, v in SLUG_TO_VOLUME.items()}

OPEN_PUNCT_SET = set(["“", "‘", "（", "《", "〈", "【", "〔", "『", "「", "〖", "［", "(", "[", "{", "<"])
CLOSE_PUNCT_SET = set([
    "，", "。", "！", "？", "；", "：", "、", "”", "’", "）", "》", "〉", "】", "〕", "』", "」", "〗", "］",
    ")", "]", "}", ">", ".", ",", "!", "?", ";", ":", "…", "—", "～", "~", "·", "-", "–", "\"", "'",
    "/", "\\", "_", "@", "%", "#", "&", "=", "+"
])
ALL_PUNCT_SET = OPEN_PUNCT_SET | CLOSE_PUNCT_SET


def is_pure_punct(token: str) -> bool:
    if not token:
        return False
    return all(ch in ALL_PUNCT_SET for ch in token)


def strip_spaces(text: str) -> str:
    """Remove spaces/tabs/carriage-returns while preserving newlines."""
    return re.sub(r"[ \t\r\u3000]+", "", text or "")


def get_clean_paragraphs(x_text: str) -> list[str]:
    """Split corpus x by \\n and remove intra-line whitespace."""
    if not x_text:
        return []
    raw_lines = x_text.split("\n")
    return [strip_spaces(line) for line in raw_lines]


def load_corpus() -> list[dict]:
    content = CORPUS_JS_PATH.read_text(encoding="utf-8")
    idx = content.find("[")
    ridx = content.rfind("]")
    if idx == -1 or ridx == -1:
        raise ValueError(f"Invalid corpus.js format in {CORPUS_JS_PATH}")
    return json.loads(content[idx : ridx + 1])


def save_corpus(corpus_list: list[dict]) -> None:
    js_text = "window.STARREAD_CORPUS = " + json.dumps(corpus_list, ensure_ascii=False, indent=2) + ";\n"
    CORPUS_JS_PATH.write_text(js_text, encoding="utf-8")


def find_seg_files(target: str | None = None) -> list[Path]:
    """
    Find segmentation JSON files.
    - If target is None or 'all': return all pipeline/seg/*/*.json sorted.
    - If target is a volume slug (e.g. '1a'): return all pipeline/seg/1a/*.json sorted.
    - Otherwise treat target as a story id (e.g. 'pep-g1-001'): search across pipeline/seg/*/<id>.json.
    """
    if not SEG_DIR.exists():
        return []
    if target is None or target.lower() == "all":
        return sorted(SEG_DIR.glob("*/*.json"))
    if target in SLUG_TO_VOLUME:
        vol_dir = SEG_DIR / target
        if not vol_dir.exists():
            return []
        return sorted(vol_dir.glob("*.json"))
    # Search by story ID
    matches = sorted(SEG_DIR.glob(f"*/{target}.json"))
    if not matches and target.endswith(".json") and Path(target).exists():
        return [Path(target)]
    return matches
