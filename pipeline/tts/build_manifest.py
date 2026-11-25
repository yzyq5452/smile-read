# -*- coding: utf-8 -*-
"""
pipeline/tts/build_manifest.py
Builds `starread_data/audio_manifest.js` from completed `pipeline/tts/meta/*.json`
and verified `starread_data/audio/<id>.mp3` files. Supports `--status` reporting.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

try:
    from pipeline.tts import _env  # noqa: F401
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
    from pipeline.tts import _env  # noqa: F401
from pipeline.common import SLUG_TO_VOLUME, VOLUME_TO_SLUG, load_corpus
from pipeline.tts._env import AUDIO_MANIFEST_JS_PATH, AUDIO_OUT_DIR, META_DIR, VOICE_PLAN_PATH


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(text, encoding="utf-8")
    os.replace(tmp_path, path)


def _load_plan_articles() -> dict[str, dict] | None:
    if not VOICE_PLAN_PATH.exists():
        return None
    try:
        plan_doc = json.loads(VOICE_PLAN_PATH.read_text(encoding="utf-8"))
        return plan_doc.get("articles", {})
    except Exception:
        return None


def compute_manifest_entries() -> tuple[dict[str, dict], set[str]]:
    manifest: dict[str, dict] = {}
    stale_ids: set[str] = set()
    if not META_DIR.exists():
        META_DIR.mkdir(parents=True, exist_ok=True)

    plan_articles = _load_plan_articles()
    meta_files = sorted(META_DIR.glob("*.json"))
    for mf in meta_files:
        try:
            meta = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if meta.get("status") != "ok":
            continue
        sid = meta.get("id")
        if not sid:
            continue
        mp3_path = AUDIO_OUT_DIR / f"{sid}.mp3"
        if not mp3_path.exists() or mp3_path.stat().st_size < 512:
            continue

        if plan_articles is not None:
            entry = plan_articles.get(sid)
            if not entry:
                stale_ids.add(sid)
                continue
            expected_units = len(entry.get("units", []))
            expected_hash = entry.get("content_hash")
            if (
                len(meta.get("units_timestamps", [])) != expected_units
                or not expected_hash
                or meta.get("content_hash") != expected_hash
            ):
                stale_ids.add(sid)
                continue

        manifest[sid] = {
            "src": f"./starread_data/audio/{sid}.mp3",
            "d": round(float(meta["duration"]), 3),
            "v": meta["speaker"],
            "s": [[round(float(a), 3), round(float(b), 3)] for a, b in meta["units_timestamps"]],
        }

    return manifest, stale_ids


def _write_manifest_file(manifest: dict[str, dict]) -> None:
    js_text = (
        "// 由 pipeline/tts/build_manifest.py 自动生成，请勿手工修改\n"
        "window.STARREAD_AUDIO_MANIFEST = "
        + json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    atomic_write_text(AUDIO_MANIFEST_JS_PATH, js_text)


def build_manifest(verbose: bool = True) -> dict[str, dict]:
    manifest, stale_ids = compute_manifest_entries()
    _write_manifest_file(manifest)
    if verbose:
        print(
            f"[MANIFEST] 已更新 {AUDIO_MANIFEST_JS_PATH}"
            f"（有效已配音 {len(manifest)} 篇，跳过过期旧音频 {len(stale_ids)} 篇）"
        )
    return manifest


def print_status() -> None:
    corpus = load_corpus()
    manifest, stale_ids = compute_manifest_entries()
    _write_manifest_file(manifest)

    total_by_vol: dict[str, int] = defaultdict(int)
    done_by_vol: dict[str, int] = defaultdict(int)
    stale_by_vol: dict[str, int] = defaultdict(int)
    missing_by_vol: dict[str, int] = defaultdict(int)
    stale_in_corpus: list[str] = []

    for story in corpus:
        sid = story["id"]
        vol = story.get("v", "未知")
        total_by_vol[vol] += 1
        if sid in manifest:
            done_by_vol[vol] += 1
        elif sid in stale_ids:
            stale_by_vol[vol] += 1
            stale_in_corpus.append(sid)
        else:
            missing_by_vol[vol] += 1

    rtfs: list[float] = []
    total_audio_sec = 0.0
    low_conf: list[tuple[str, float]] = []
    for mf in sorted(META_DIR.glob("*.json")):
        try:
            m = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if m.get("status") != "ok" or m.get("id") not in manifest:
            continue
        total_audio_sec += float(m.get("duration", 0.0))
        if m.get("rtf"):
            rtfs.append(float(m["rtf"]))
        for conf in m.get("couplet_confidences", []):
            if conf < 0.72:
                low_conf.append((m["id"], conf))

    valid_cnt = sum(done_by_vol.values())
    stale_cnt = sum(stale_by_vol.values())
    missing_cnt = sum(missing_by_vol.values())

    print(
        f"=== StarRead 本地配音进度: 有效已配音 {valid_cnt} / {len(corpus)} 篇 "
        f"({valid_cnt*100/len(corpus):.1f}%) | 内容变更待重录 {stale_cnt} 篇 | 尚未配音 {missing_cnt} 篇 ==="
    )
    print(f"有效音频总时长: {total_audio_sec/60:.1f} 分钟 | 音频目录占用: "
          f"{sum(p.stat().st_size for p in AUDIO_OUT_DIR.glob('*.mp3'))/1024/1024:.2f} MB" if AUDIO_OUT_DIR.exists() else "")
    if rtfs:
        print(f"平均实测 RTF: {sum(rtfs)/len(rtfs):.3f}")

    print("\n分册进度:")
    for slug, vol in SLUG_TO_VOLUME.items():
        tot = total_by_vol[vol]
        dn = done_by_vol[vol]
        st = stale_by_vol[vol]
        ms = missing_by_vol[vol]
        print(f"  {slug} {vol}: 有效 {dn:2d} / {tot:2d} | 待重录 {st:2d} | 未配音 {ms:2d}")

    if stale_in_corpus:
        print(f"\n[待重录篇目 ({len(stale_in_corpus)} 篇)]: {', '.join(stale_in_corpus)}")
    extra_stale = sorted(stale_ids - {s["id"] for s in corpus})
    if extra_stale:
        print(f"[孤立过期音频 ({len(extra_stale)} 篇)]: {', '.join(extra_stale)}")

    if low_conf:
        print(f"\n[提示] 存在 {len(low_conf)} 个低置信度古诗短联对齐 (<0.72): {low_conf[:10]}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build StarRead audio_manifest.js and show progress")
    parser.add_argument("--status", action="store_true", help="Print detailed completion statistics")
    args = parser.parse_args()
    if args.status:
        print_status()
    else:
        build_manifest(verbose=True)


if __name__ == "__main__":
    main()
