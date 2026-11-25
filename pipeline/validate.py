# -*- coding: utf-8 -*-
"""
pipeline/validate.py
Strict schema, punctuation attachment, verbatim fidelity, and PDF artifact validator
for `pipeline/seg/<slug>/<id>.json`.

Usage:
  py pipeline/validate.py 1a
  py pipeline/validate.py pep-g1-001
  py pipeline/validate.py all
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    from pipeline.common import (
        CLOSE_PUNCT_SET,
        OPEN_PUNCT_SET,
        SEG_DIR,
        SLUG_TO_VOLUME,
        VOLUME_TO_SLUG,
        find_seg_files,
        is_pure_punct,
        load_corpus,
        strip_spaces,
    )
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from pipeline.common import (
        CLOSE_PUNCT_SET,
        OPEN_PUNCT_SET,
        SEG_DIR,
        SLUG_TO_VOLUME,
        VOLUME_TO_SLUG,
        find_seg_files,
        is_pure_punct,
        load_corpus,
        strip_spaces,
    )

REQUIRED_FIELDS: tuple[str, ...] = (
    "id",
    "volume",
    "slug",
    "title",
    "author",
    "author_meta",
    "source_text",
    "paragraphs",
    "status",
    "verified_from_pdf",
)

CIRCLED_NUM_RE = re.compile(r"[\u2460-\u2473\u3251-\u325f\u32b1-\u32bf]")
ISOLATED_ANNOT_LETTER_RE = re.compile(
    r"[\u4e00-\u9fff][a-z](?=[\u4e00-\u9fff，。！？；：、”’）\s]|$)"
)


def _check_word_list(words: object, label: str, errors: list[str]) -> str | None:
    if not isinstance(words, list) or not words:
        errors.append(f"{label} 必须是非空词列表")
        return None
    for idx, w in enumerate(words):
        if not isinstance(w, str) or not w:
            errors.append(f"{label}[{idx}] 为空或非字符串: {w!r}")
            continue
        if re.search(r"\s", w):
            errors.append(f"{label}[{idx}] 词内包含空白字符: {w!r}")
        if is_pure_punct(w):
            errors.append(f"{label}[{idx}] 存在纯标点词块: {w!r}")
        if w[-1] in OPEN_PUNCT_SET:
            errors.append(f"{label}[{idx}] 开标点未附着下一词词首（落在词尾）: {w!r}")
        if w[0] in CLOSE_PUNCT_SET and not (
            idx == 0 and (w.startswith("——") or w.startswith("……"))
        ):
            errors.append(f"{label}[{idx}] 闭标点未附着上一词词尾（落在词首）: {w!r}")
    return "".join(w for w in words if isinstance(w, str))


def _check_artifacts(text: str, label: str, errors: list[str]) -> None:
    m_num = CIRCLED_NUM_RE.search(text)
    if m_num:
        errors.append(f"{label} 残留注释圆圈数字 {m_num.group(0)!r}")
    m_let = ISOLATED_ANNOT_LETTER_RE.search(text)
    if m_let:
        errors.append(f"{label} 残留孤立小写注释字母 {m_let.group(0)!r}")


def _first_diff_context(expected: str, actual: str) -> str:
    limit = min(len(expected), len(actual))
    diff_pos = limit
    for i in range(limit):
        if expected[i] != actual[i]:
            diff_pos = i
            break
    start = max(0, diff_pos - 12)
    return (
        f"首个差异位置={diff_pos} | "
        f"期望={expected[start:diff_pos + 20]!r} vs 实际={actual[start:diff_pos + 20]!r}"
    )


def validate_file(path: Path, corpus_by_id: dict[str, dict]) -> list[str]:
    errors: list[str] = []
    prefix = path.name

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"{prefix}: JSON 解析失败: {exc}"]

    if not isinstance(data, dict):
        return [f"{prefix}: 顶层必须是 JSON 对象"]

    missing = [k for k in REQUIRED_FIELDS if k not in data]
    if missing:
        errors.append(f"{prefix}: 缺少必需字段 {missing}")
        return errors

    sid = data["id"]
    if not isinstance(sid, str) or not sid:
        errors.append(f"{prefix}: id 非法: {sid!r}")
        return errors
    prefix = f"{sid} ({path.name})"

    if path.stem != sid:
        errors.append(f"{prefix}: 文件名 {path.name} 与 id {sid} 不一致")

    corpus_entry = corpus_by_id.get(sid)
    if corpus_entry is None:
        errors.append(f"{prefix}: id 不存在于 starread_data/corpus.js")
        return errors

    expected_vol = corpus_entry.get("v")
    expected_slug = VOLUME_TO_SLUG.get(expected_vol, "")
    if data["volume"] != expected_vol:
        errors.append(f"{prefix}: volume={data['volume']!r} 与 corpus.js 不一致 ({expected_vol!r})")
    if data["slug"] != expected_slug:
        errors.append(f"{prefix}: slug={data['slug']!r} 与期望不一致 ({expected_slug!r})")
    if path.parent.name != expected_slug:
        errors.append(f"{prefix}: 所在目录 {path.parent.name!r} 与 slug {expected_slug!r} 不一致")

    if data["status"] != "segmented":
        errors.append(f"{prefix}: status 必须为 'segmented'，实际为 {data['status']!r}")
    if data["verified_from_pdf"] is not True:
        errors.append(f"{prefix}: verified_from_pdf 必须为 true，实际为 {data['verified_from_pdf']!r}")

    title = data["title"]
    if not isinstance(title, dict) or title.get("tts") is not None:
        errors.append(f"{prefix}: title 必须是 {{'words': [...], 'tts': null}}")
    else:
        title_joined = _check_word_list(title.get("words"), f"{prefix}.title.words", errors)
        if title_joined is not None:
            expected_title = strip_spaces(corpus_entry.get("t", ""))
            if title_joined != expected_title:
                errors.append(
                    f"{prefix}: title 拼接 {title_joined!r} 与 corpus.t {expected_title!r} 不一致"
                )
            _check_artifacts(title_joined, f"{prefix}.title", errors)

    author = data["author"]
    author_joined: str | None = None
    if author is not None:
        if not isinstance(author, dict) or author.get("tts") is not None:
            errors.append(f"{prefix}: author 必须为 null 或 {{'words': [...], 'tts': null}}")
        else:
            author_joined = _check_word_list(author.get("words"), f"{prefix}.author.words", errors)
            if author_joined is not None:
                _check_artifacts(author_joined, f"{prefix}.author", errors)

    author_meta = data["author_meta"]
    if not isinstance(author_meta, str) or not author_meta.strip():
        errors.append(f"{prefix}: author_meta 必须是非空字符串，实际为 {author_meta!r}")
    elif author_joined is not None and author_meta != author_joined:
        errors.append(f"{prefix}: author_meta={author_meta!r} 与 author 词块拼接 {author_joined!r} 不一致")

    source_text = data["source_text"]
    if not isinstance(source_text, str) or not strip_spaces(source_text).replace("\n", ""):
        errors.append(f"{prefix}: source_text 必须是非空字符串")
    else:
        _check_artifacts(source_text, f"{prefix}.source_text", errors)

    paragraphs = data["paragraphs"]
    if not isinstance(paragraphs, list) or not paragraphs:
        errors.append(f"{prefix}: paragraphs 必须是非空数组")
        return errors

    para_texts: list[str] = []
    for p_idx, p_obj in enumerate(paragraphs):
        if not isinstance(p_obj, dict):
            errors.append(f"{prefix}: paragraphs[{p_idx}] 必须是对象")
            continue
        role = p_obj.get("role")
        if role is not None and role != "subheading":
            errors.append(f"{prefix}: paragraphs[{p_idx}].role 非法: {role!r}")
        sents = p_obj.get("sentences")
        if not isinstance(sents, list) or not sents:
            errors.append(f"{prefix}: paragraphs[{p_idx}].sentences 必须是非空数组")
            continue
        sent_strs: list[str] = []
        for s_idx, s_obj in enumerate(sents):
            if not isinstance(s_obj, dict) or s_obj.get("tts") is not None:
                errors.append(f"{prefix}: paragraphs[{p_idx}].sentences[{s_idx}] 必须含 'tts': null")
                continue
            joined = _check_word_list(
                s_obj.get("words"),
                f"{prefix}.paragraphs[{p_idx}].sentences[{s_idx}].words",
                errors,
            )
            if joined is not None:
                sent_strs.append(joined)
        if sent_strs:
            para_joined = "".join(sent_strs)
            _check_artifacts(para_joined, f"{prefix}.paragraphs[{p_idx}]", errors)
            para_texts.append(para_joined)

    if isinstance(source_text, str) and para_texts:
        expected_lines = [
            strip_spaces(line) for line in source_text.split("\n") if strip_spaces(line)
        ]
        expected_body = "\n".join(expected_lines)
        actual_body = "\n".join(para_texts)
        if expected_body != actual_body:
            errors.append(f"{prefix}: 逐字保真校验失败（{_first_diff_context(expected_body, actual_body)}）")

    return errors


def validate_target(target: str = "all") -> tuple[bool, list[Path], list[str]]:
    corpus = load_corpus()
    corpus_by_id = {s["id"]: s for s in corpus}
    files = find_seg_files(target)
    errors: list[str] = []

    if target in SLUG_TO_VOLUME:
        vol_name = SLUG_TO_VOLUME[target]
        expected_ids = [s["id"] for s in corpus if s.get("v") == vol_name]
        found_ids = {p.stem for p in files}
        missing_ids = [sid for sid in expected_ids if sid not in found_ids]
        if missing_ids:
            errors.append(
                f"{target} ({vol_name}) 缺少 {len(missing_ids)}/{len(expected_ids)} 篇分词文件: "
                + ", ".join(missing_ids)
            )
    elif target.lower() != "all" and not files:
        errors.append(f"未找到目标分词文件: {target}")

    for path in files:
        errors.extend(validate_file(path, corpus_by_id))

    return (len(errors) == 0 and len(files) > 0), files, errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate StarRead segmentation JSON files")
    parser.add_argument("target", nargs="?", default="all", help="Volume slug (e.g. 1a), article id, or 'all'")
    args = parser.parse_args()

    ok, files, errors = validate_target(args.target)
    if not files and not errors:
        print(f"[WARN] 未找到任何分词文件 (target={args.target})")
        sys.exit(1)

    if errors:
        print(f"[FAIL] 校验未通过（共检查 {len(files)} 个文件，发现 {len(errors)} 处错误）:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(1)

    if args.target in SLUG_TO_VOLUME:
        vol_name = SLUG_TO_VOLUME[args.target]
        corpus_cnt = sum(1 for s in load_corpus() if s.get("v") == vol_name)
        print(f"[PASS] {args.target} ({vol_name}): {len(files)}/{corpus_cnt} PASS")
    else:
        print(f"[PASS] target={args.target}: {len(files)}/{len(files)} PASS")


if __name__ == "__main__":
    main()
