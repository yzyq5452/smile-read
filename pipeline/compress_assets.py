# -*- coding: utf-8 -*-
"""
pipeline/compress_assets.py
Batch-compress existing StarRead audio MP3s (duration-preserving) and book covers
without changing any sentence timestamps or breaking resume state.

Usage:
  py -3.12 pipeline/compress_assets.py audio --dry-run
  py -3.12 pipeline/compress_assets.py audio --bitrate 48000
  py -3.12 pipeline/compress_assets.py covers --dry-run
  py -3.12 pipeline/compress_assets.py covers
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

try:
    from pipeline.tts import _env  # noqa: F401
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from pipeline.tts import _env  # noqa: F401

import av
from PIL import Image

from pipeline.common import CORPUS_JS_PATH, ROOT_DIR, STARREAD_DATA_DIR
from pipeline.tts._env import AUDIO_OUT_DIR, META_DIR
from pipeline.tts.build_manifest import atomic_write_text

DEFAULT_COVERS_DIR = STARREAD_DATA_DIR / "covers"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _fmt_mb(num_bytes: int | float) -> str:
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def probe_mp3(path: Path) -> tuple[int, float, int]:
    """Return (sample_rate, duration_sec, effective_bitrate_bps) for an MP3 file."""
    file_size = path.stat().st_size
    with av.open(str(path), mode="r") as container:
        if not container.streams.audio:
            raise RuntimeError(f"无音频流: {path}")
        stream = container.streams.audio[0]
        sr = int(stream.rate or 24000)
        dur = float(container.duration) / av.time_base if container.duration else 0.0
        if dur <= 0.0 and stream.duration and stream.time_base:
            dur = float(stream.duration * stream.time_base)
        if dur > 0.0:
            eff_bps = int(round(file_size * 8.0 / dur))
        else:
            eff_bps = int(container.bit_rate or 0)
        return sr, dur, eff_bps


def reencode_mp3_lossless_duration(src_path: Path, target_bitrate: int) -> dict:
    """Re-encode an MP3 to target_bitrate while verifying sample-level duration parity."""
    orig_bytes = src_path.stat().st_size
    sr, dur, orig_bps = probe_mp3(src_path)

    tmp_path = src_path.with_name(src_path.stem + ".reencode.tmp.mp3")
    if tmp_path.exists():
        tmp_path.unlink()

    orig_samples = 0
    try:
        out_container = av.open(str(tmp_path), mode="w", format="mp3")
        try:
            ost = out_container.add_stream("libmp3lame", rate=sr, layout="mono")
            ost.bit_rate = target_bitrate
            resampler = av.AudioResampler(format=ost.format.name, layout="mono", rate=sr)

            with av.open(str(src_path), mode="r") as inp_container:
                for frame in inp_container.decode(audio=0):
                    orig_samples += frame.samples
                    frame.pts = None
                    for rframe in resampler.resample(frame):
                        for pkt in ost.encode(rframe):
                            out_container.mux(pkt)

            for rframe in resampler.resample(None):
                for pkt in ost.encode(rframe):
                    out_container.mux(pkt)
            for pkt in ost.encode(None):
                out_container.mux(pkt)
        finally:
            out_container.close()

        if not tmp_path.exists() or tmp_path.stat().st_size < 512:
            raise RuntimeError(f"重编码输出异常或过小: {tmp_path}")

        new_samples = 0
        with av.open(str(tmp_path), mode="r") as check_container:
            for frame in check_container.decode(audio=0):
                new_samples += frame.samples

        if orig_samples <= 0:
            raise RuntimeError(f"原音频采样数为 0: {src_path}")

        drift_ms = abs(new_samples - orig_samples) / float(sr) * 1000.0
        if drift_ms > 50.0:
            raise RuntimeError(
                f"时长校验失败 ({src_path.name}): 原采样={orig_samples}, 新采样={new_samples}, 偏差={drift_ms:.2f}ms"
            )

        new_bytes = tmp_path.stat().st_size
        os.replace(tmp_path, src_path)
        return {
            "orig_bytes": orig_bytes,
            "new_bytes": new_bytes,
            "drift_ms": drift_ms,
            "orig_bps": orig_bps,
            "duration": dur,
        }
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def update_meta_bitrate(meta_path: Path, target_bitrate: int) -> bool:
    """Update only the bitrate field in a TTS meta JSON without touching hash/timestamps."""
    if not meta_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    if meta.get("bitrate") == target_bitrate:
        return False
    meta["bitrate"] = target_bitrate
    atomic_write_text(meta_path, json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
    return True


def _is_candidate_mp3(path: Path) -> bool:
    name = path.name.lower()
    return name.endswith(".mp3") and not name.endswith(".tmp.mp3") and not name.endswith(".reencode.tmp.mp3")


def cmd_audio(args: argparse.Namespace) -> int:
    audio_dir: Path = args.audio_dir
    meta_dir: Path = args.meta_dir
    target_bitrate: int = args.bitrate

    if not (16000 <= target_bitrate <= 192000):
        print(f"[ERROR] --bitrate 必须在 16000 到 192000 之间，当前为: {target_bitrate}", file=sys.stderr)
        return 1

    if not audio_dir.exists():
        print(f"[ERROR] 音频目录不存在: {audio_dir}", file=sys.stderr)
        return 1

    active_tmps = [p for p in audio_dir.glob("*.tmp.mp3") if not p.name.endswith(".reencode.tmp.mp3")]
    if active_tmps and not args.dry_run and not args.force_concurrent:
        print(
            f"[ABORT] 检测到 {len(active_tmps)} 个正在生成的临时文件（如 {active_tmps[0].name}），"
            "说明 generate_tts.py 可能正在运行。请等待其完成或暂停后再压缩音频"
            "（若确认无进程在写，可加 --force-concurrent）。",
            file=sys.stderr,
        )
        return 2

    mp3_files = sorted(p for p in audio_dir.iterdir() if p.is_file() and _is_candidate_mp3(p))
    if not mp3_files:
        print(f"[AUDIO] {audio_dir} 中没有可处理的 MP3 文件。")
        return 0

    now = time.time()
    to_process: list[tuple[Path, int, int]] = []
    skipped_recent: list[Path] = []
    skipped_already: list[tuple[Path, int]] = []
    probe_errors: list[tuple[Path, str]] = []
    total_orig_bytes = 0
    est_after_bytes = 0

    for p in mp3_files:
        fsize = p.stat().st_size
        total_orig_bytes += fsize
        if not args.dry_run and not args.force_concurrent and (now - p.stat().st_mtime) < 5.0:
            skipped_recent.append(p)
            est_after_bytes += fsize
            continue
        try:
            _sr, dur, eff_bps = probe_mp3(p)
        except Exception as exc:
            probe_errors.append((p, str(exc)))
            est_after_bytes += fsize
            continue

        if eff_bps > 0 and eff_bps <= target_bitrate + 4000:
            skipped_already.append((p, fsize))
            est_after_bytes += fsize
        else:
            to_process.append((p, fsize, eff_bps))
            if dur > 0:
                est_after_bytes += int(round(dur * target_bitrate / 8.0))
            else:
                est_after_bytes += fsize

    print(
        f"[AUDIO] 扫描 {len(mp3_files)} 个 MP3 | 需压缩 {len(to_process)} 个 | "
        f"已达标跳过 {len(skipped_already)} 个 | 刚写入跳过 {len(skipped_recent)} 个 | "
        f"读取异常 {len(probe_errors)} 个 | 目标码率={target_bitrate // 1000}kbps",
        flush=True,
    )
    for p, err in probe_errors[:10]:
        print(f"  [PROBE-ERR] {p.name}: {err}", file=sys.stderr)

    if args.dry_run:
        saved = max(0, total_orig_bytes - est_after_bytes)
        pct = (saved / total_orig_bytes * 100.0) if total_orig_bytes else 0.0
        print(
            f"[DRY-RUN] 当前总大小: {_fmt_mb(total_orig_bytes)} -> 预估压缩后: {_fmt_mb(est_after_bytes)} "
            f"(预计节省 {_fmt_mb(saved)}, {pct:.1f}%)，未修改任何文件。"
        )
        return 0 if not probe_errors else 1

    if not to_process:
        print(f"[AUDIO] 全部文件均已在 {target_bitrate // 1000}kbps 及以下，无需压缩。")
        return 0 if not probe_errors else 1

    compressed_cnt = 0
    failed: list[tuple[str, str]] = []
    before_processed_bytes = 0
    after_processed_bytes = 0
    max_drift_ms = 0.0
    meta_updated_cnt = 0
    total_todo = len(to_process)

    def _work(item: tuple[Path, int, int]) -> tuple[str, dict]:
        path, _sz, _bps = item
        res = reencode_mp3_lossless_duration(path, target_bitrate)
        meta_changed = update_meta_bitrate(meta_dir / f"{path.stem}.json", target_bitrate)
        res["meta_changed"] = meta_changed
        return path.name, res

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(_work, item): item[0] for item in to_process}
        done_n = 0
        for fut in as_completed(futures):
            done_n += 1
            src = futures[fut]
            try:
                _name, res = fut.result()
                compressed_cnt += 1
                before_processed_bytes += res["orig_bytes"]
                after_processed_bytes += res["new_bytes"]
                max_drift_ms = max(max_drift_ms, res["drift_ms"])
                if res.get("meta_changed"):
                    meta_updated_cnt += 1
            except Exception as exc:
                failed.append((src.name, str(exc)))
                before_processed_bytes += src.stat().st_size if src.exists() else 0
                after_processed_bytes += src.stat().st_size if src.exists() else 0

            if done_n % 25 == 0 or done_n == total_todo:
                print(
                    f"[AUDIO] 进度 {done_n}/{total_todo} | 成功={compressed_cnt} | 失败={len(failed)} | "
                    f"已省 {_fmt_mb(max(0, before_processed_bytes - after_processed_bytes))}",
                    flush=True,
                )

    kept_bytes = sum(sz for _p, sz in skipped_already) + sum(p.stat().st_size for p in skipped_recent if p.exists())
    total_after_bytes = kept_bytes + after_processed_bytes
    saved_bytes = max(0, total_orig_bytes - total_after_bytes)
    saved_pct = (saved_bytes / total_orig_bytes * 100.0) if total_orig_bytes else 0.0

    print(
        f"[AUDIO DONE] 压缩={compressed_cnt}, 跳过={len(skipped_already) + len(skipped_recent)}, 失败={len(failed)} | "
        f"总大小: {_fmt_mb(total_orig_bytes)} -> {_fmt_mb(total_after_bytes)} "
        f"(节省 {_fmt_mb(saved_bytes)}, {saved_pct:.1f}%) | 最大时长偏差={max_drift_ms:.2f}ms | "
        f"更新meta={meta_updated_cnt} 篇"
    )
    for name, err in failed[:20]:
        print(f"  [FAIL] {name}: {err}", file=sys.stderr)
    return 1 if (failed or probe_errors) else 0


def _load_corpus_raw(corpus_path: Path) -> list[dict]:
    content = corpus_path.read_text(encoding="utf-8")
    idx = content.find("[")
    ridx = content.rfind("]")
    if idx == -1 or ridx == -1:
        raise ValueError(f"无法解析 corpus.js 格式: {corpus_path}")
    return json.loads(content[idx : ridx + 1])


def _process_single_cover(
    src_path: Path,
    fmt: str,
    max_width: int,
    max_height: int,
    quality: int,
) -> dict:
    orig_bytes = src_path.stat().st_size
    ext = ".webp" if fmt == "webp" else ".jpg"
    dst_path = src_path.with_suffix(ext)
    tmp_path = src_path.with_name(f"{src_path.stem}{ext}.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    try:
        with Image.open(src_path) as im:
            rgb = im.convert("RGB")
            rgb.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)
            if fmt == "webp":
                rgb.save(tmp_path, format="WEBP", quality=quality, method=6)
            else:
                rgb.save(tmp_path, format="JPEG", quality=quality, optimize=True, progressive=True)

        if not tmp_path.exists() or tmp_path.stat().st_size < 256:
            raise RuntimeError(f"封面输出过小或不存在: {tmp_path}")

        with Image.open(tmp_path) as chk:
            chk.verify()

        new_bytes = tmp_path.stat().st_size
        os.replace(tmp_path, dst_path)
        return {
            "src": src_path,
            "dst": dst_path,
            "orig_bytes": orig_bytes,
            "new_bytes": new_bytes,
        }
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def cmd_covers(args: argparse.Namespace) -> int:
    covers_dir: Path = args.covers_dir
    corpus_path: Path = args.corpus_path
    fmt: str = args.format
    max_w: int = args.max_width
    max_h: int = args.max_height
    quality: int = args.quality if args.quality is not None else (78 if fmt == "webp" else 75)

    if not covers_dir.exists():
        print(f"[ERROR] 封面目录不存在: {covers_dir}", file=sys.stderr)
        return 1

    all_imgs = sorted(
        p
        for p in covers_dir.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS and ".tmp" not in p.name.lower()
    )
    if not all_imgs:
        print(f"[COVERS] {covers_dir} 中没有找到图片文件。")
        return 0

    to_process: list[Path] = []
    skipped: list[tuple[Path, int]] = []
    inspect_errors: list[tuple[Path, str]] = []
    total_orig_bytes = 0

    for p in all_imgs:
        fsize = p.stat().st_size
        total_orig_bytes += fsize
        try:
            with Image.open(p) as im:
                w, h = im.size
        except Exception as exc:
            inspect_errors.append((p, str(exc)))
            continue

        suf = p.suffix.lower()
        if fmt == "webp" and suf == ".webp" and w <= max_w and h <= max_h:
            skipped.append((p, fsize))
        elif fmt == "jpg" and suf in (".jpg", ".jpeg") and w <= max_w and h <= max_h and fsize <= 25 * 1024:
            skipped.append((p, fsize))
        else:
            to_process.append(p)

    print(
        f"[COVERS] 扫描 {len(all_imgs)} 张图片 | 需处理 {len(to_process)} 张 | "
        f"已达标跳过 {len(skipped)} 张 | 读取异常 {len(inspect_errors)} 张 | "
        f"目标={fmt.upper()} <= {max_w}x{max_h} q={quality}",
        flush=True,
    )
    for p, err in inspect_errors[:10]:
        print(f"  [IMG-ERR] {p.name}: {err}", file=sys.stderr)

    if args.dry_run:
        est_ratio = 0.28 if fmt == "webp" else 0.35
        est_process = sum(p.stat().st_size for p in to_process) * est_ratio
        est_after = sum(sz for _p, sz in skipped) + est_process
        print(
            f"[DRY-RUN] 当前总大小: {_fmt_mb(total_orig_bytes)} -> 预估压缩后: ~{_fmt_mb(est_after)} "
            f"(参考估算，未修改任何文件)。"
        )
        return 0 if not inspect_errors else 1

    if to_process:
        converted: list[dict] = []
        failed: list[tuple[str, str]] = []
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = {
                pool.submit(_process_single_cover, p, fmt, max_w, max_h, quality): p
                for p in to_process
            }
            done_n = 0
            total_todo = len(to_process)
            for fut in as_completed(futures):
                done_n += 1
                src = futures[fut]
                try:
                    converted.append(fut.result())
                except Exception as exc:
                    failed.append((src.name, str(exc)))
                if done_n % 100 == 0 or done_n == total_todo:
                    print(
                        f"[COVERS] 进度 {done_n}/{total_todo} | 成功={len(converted)} | 失败={len(failed)}",
                        flush=True,
                    )
    else:
        converted = []
        failed = []

    corpus_updated_cnt = 0
    removed_orig_cnt = 0
    if fmt == "webp" and not failed and not inspect_errors:
        if corpus_path.exists():
            corpus = _load_corpus_raw(corpus_path)
            for story in corpus:
                cov = story.get("cover")
                if not isinstance(cov, str) or not cov.strip():
                    continue
                cov_clean = cov.strip()
                cov_path = Path(cov_clean)
                stem = cov_path.stem
                webp_disk = covers_dir / f"{stem}.webp"
                if webp_disk.exists() and cov_path.suffix.lower() != ".webp":
                    new_cov = cov_clean[: cov_clean.rfind(".")] + ".webp"
                    if new_cov != cov_clean:
                        story["cover"] = new_cov
                        corpus_updated_cnt += 1
            if corpus_updated_cnt > 0:
                js_text = "window.STARREAD_CORPUS = " + json.dumps(corpus, ensure_ascii=False, indent=2) + ";\n"
                atomic_write_text(corpus_path, js_text)

        if not args.keep_originals:
            for item in converted:
                src_p: Path = item["src"]
                dst_p: Path = item["dst"]
                if src_p != dst_p and src_p.exists() and dst_p.exists() and dst_p.stat().st_size >= 256:
                    src_p.unlink()
                    removed_orig_cnt += 1

    final_imgs = [
        p for p in covers_dir.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS and ".tmp" not in p.name.lower()
    ]
    total_after_bytes = sum(p.stat().st_size for p in final_imgs)
    saved_bytes = max(0, total_orig_bytes - total_after_bytes)
    saved_pct = (saved_bytes / total_orig_bytes * 100.0) if total_orig_bytes else 0.0

    print(
        f"[COVERS DONE] 处理={len(converted)}, 跳过={len(skipped)}, 失败={len(failed)} | "
        f"目录总大小: {_fmt_mb(total_orig_bytes)} -> {_fmt_mb(total_after_bytes)} "
        f"(节省 {_fmt_mb(saved_bytes)}, {saved_pct:.1f}%) | "
        f"更新 corpus.js={corpus_updated_cnt} 处 | 清理旧原图={removed_orig_cnt} 张"
    )
    for name, err in failed[:20]:
        print(f"  [FAIL] {name}: {err}", file=sys.stderr)
    return 1 if (failed or inspect_errors) else 0


def build_parser() -> argparse.ArgumentParser:
    default_workers = max(2, min(6, os.cpu_count() or 4))
    parser = argparse.ArgumentParser(description="Compress existing StarRead audio MP3s and cover images")
    sub = parser.add_subparsers(dest="command", required=True)

    p_audio = sub.add_parser("audio", help="Re-encode existing MP3 files to a lower bitrate")
    p_audio.add_argument("--bitrate", type=int, default=48000, help="Target MP3 bitrate in bps (default: 48000)")
    p_audio.add_argument("--workers", type=int, default=default_workers, help="Concurrent worker threads")
    p_audio.add_argument("--dry-run", action="store_true", help="Preview savings without modifying files")
    p_audio.add_argument("--force-concurrent", action="store_true", help="Ignore active .tmp.mp3 guard")
    p_audio.add_argument("--audio-dir", type=Path, default=AUDIO_OUT_DIR, help="Target audio directory")
    p_audio.add_argument("--meta-dir", type=Path, default=META_DIR, help="Target TTS metadata directory")

    p_covers = sub.add_parser("covers", help="Resize and compress cover images (default: 360x480 WebP)")
    p_covers.add_argument("--format", choices=["webp", "jpg"], default="webp", help="Output image format")
    p_covers.add_argument("--max-width", type=int, default=360, help="Max cover width in pixels (default: 360)")
    p_covers.add_argument("--max-height", type=int, default=480, help="Max cover height in pixels (default: 480)")
    p_covers.add_argument("--quality", type=int, default=None, help="Output quality (default: 78 for webp, 75 for jpg)")
    p_covers.add_argument("--keep-originals", action="store_true", help="Keep original JPGs after WebP conversion")
    p_covers.add_argument("--workers", type=int, default=default_workers, help="Concurrent worker threads")
    p_covers.add_argument("--dry-run", action="store_true", help="Preview savings without modifying files")
    p_covers.add_argument("--covers-dir", type=Path, default=DEFAULT_COVERS_DIR, help="Target covers directory")
    p_covers.add_argument("--corpus-path", type=Path, default=CORPUS_JS_PATH, help="Path to corpus.js")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "audio":
        return cmd_audio(args)
    if args.command == "covers":
        return cmd_covers(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
