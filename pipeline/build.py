# -*- coding: utf-8 -*-
"""
pipeline/build.py
Validates all `pipeline/seg/*/*.json`, creates timestamped backups, incrementally
updates `starread_data/corpus.js` and `starread_data/segments.js`, and writes
`pipeline/progress.json`.

Usage:
  py pipeline/build.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

try:
    from pipeline.common import (
        BACKUP_DIR,
        CORPUS_JS_PATH,
        PIPELINE_DIR,
        SEGMENTS_JS_PATH,
        SLUG_TO_VOLUME,
        load_corpus,
    )
    from pipeline.tts._env import VOICE_PLAN_PATH
    from pipeline.validate import validate_target
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from pipeline.common import (
        BACKUP_DIR,
        CORPUS_JS_PATH,
        PIPELINE_DIR,
        SEGMENTS_JS_PATH,
        SLUG_TO_VOLUME,
        load_corpus,
    )
    from pipeline.tts._env import VOICE_PLAN_PATH
    from pipeline.validate import validate_target

PROGRESS_PATH = PIPELINE_DIR / "progress.json"
DEFAULT_SEGMENTS_HEADER = "// 微笑伴读 · AI 手写精校分词唯一真相源数据\nwindow.STARREAD_SEGMENTS = "


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(text, encoding="utf-8")
    os.replace(tmp_path, path)


def load_segments_with_header() -> tuple[str, dict]:
    if not SEGMENTS_JS_PATH.exists():
        return DEFAULT_SEGMENTS_HEADER, {}
    raw = SEGMENTS_JS_PATH.read_text(encoding="utf-8")
    l_brace = raw.find("{")
    r_brace = raw.rfind("}")
    if l_brace == -1 or r_brace == -1:
        raise ValueError(f"Invalid segments.js format in {SEGMENTS_JS_PATH}")
    header = raw[:l_brace]
    data = json.loads(raw[l_brace : r_brace + 1])
    return header, data


def create_backup() -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = BACKUP_DIR / ts
    dest.mkdir(parents=True, exist_ok=True)
    for src in (CORPUS_JS_PATH, SEGMENTS_JS_PATH, VOICE_PLAN_PATH):
        if src.exists():
            shutil.copy2(src, dest / src.name)
    return dest


def build_all() -> None:
    ok, files, errors = validate_target("all")
    if not ok:
        print(f"[FAIL] 全量校验未通过（文件数={len(files)}, 错误数={len(errors)}），中止打包:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(1)

    backup_path = create_backup()
    print(f"[BACKUP] 已备份现有数据至 {backup_path}")

    seg_by_id: dict[str, dict] = {}
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        seg_by_id[data["id"]] = data

    corpus = load_corpus()
    seg_header, segments_map = load_segments_with_header()

    updated_corpus_count = 0
    for story in corpus:
        sid = story["id"]
        seg = seg_by_id.get(sid)
        if not seg:
            continue

        story["x"] = "\n".join(
            "".join(w for sent in p["sentences"] for w in sent["words"])
            if p.get("role") == "subheading"
            else " ".join(w for sent in p["sentences"] for w in sent["words"])
            for p in seg["paragraphs"]
        )
        author_obj = seg.get("author")
        if author_obj and author_obj.get("words"):
            story["a"] = "".join(author_obj["words"])
        else:
            story["a"] = seg["author_meta"]

        segments_map[sid] = {
            "title": seg["title"],
            "author": seg["author"],
            "paragraphs": seg["paragraphs"],
        }
        updated_corpus_count += 1

    corpus_text = "window.STARREAD_CORPUS = " + json.dumps(corpus, ensure_ascii=False, indent=2) + ";\n"
    segments_text = seg_header + json.dumps(segments_map, ensure_ascii=False, separators=(",", ":")) + ";\n"

    atomic_write_text(CORPUS_JS_PATH, corpus_text)
    atomic_write_text(SEGMENTS_JS_PATH, segments_text)

    volumes_progress: dict[str, dict] = {}
    for slug, vol_name in SLUG_TO_VOLUME.items():
        vol_ids = [s["id"] for s in corpus if s.get("v") == vol_name]
        done_ids = [sid for sid in vol_ids if sid in seg_by_id]
        remaining_ids = [sid for sid in vol_ids if sid not in seg_by_id]
        volumes_progress[slug] = {
            "volume": vol_name,
            "done": len(done_ids),
            "total": len(vol_ids),
            "remaining_ids": remaining_ids,
        }

    progress_doc = {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "total_articles": len(corpus),
        "verified_segmented": len(seg_by_id),
        "volumes": volumes_progress,
    }
    atomic_write_text(PROGRESS_PATH, json.dumps(progress_doc, ensure_ascii=False, indent=2) + "\n")

    print(f"[BUILD] 已增量更新 {CORPUS_JS_PATH} 与 {SEGMENTS_JS_PATH}（本次重扫更新 {updated_corpus_count} 篇）")
    print(f"[BUILD] 已生成进度清单 {PROGRESS_PATH}（全库重扫进度: {len(seg_by_id)} / {len(corpus)}）")


if __name__ == "__main__":
    build_all()
