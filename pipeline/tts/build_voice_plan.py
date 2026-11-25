# -*- coding: utf-8 -*-
"""
pipeline/tts/build_voice_plan.py
Generates per-article Qwen3-TTS voice & Chinese instruct plans for all 643 articles,
unified across the entire corpus using `Vivian`.

Usage:
  py -3.12 pipeline/tts/build_voice_plan.py
  py -3.12 pipeline/tts/build_voice_plan.py --verify
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

try:
    from pipeline.tts import _env  # noqa: F401
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
    from pipeline.tts import _env  # noqa: F401
from pipeline.common import SEGMENTS_JS_PATH, SLUG_TO_VOLUME, VOLUME_TO_SLUG, load_corpus
from pipeline.tts._env import VOICE_PLAN_PATH
from pipeline.tts.dynasty_map import (
    ANCIENT_AUTHOR_DYNASTY,
    CLASSICAL_BOOK_SOURCES,
    EXTRA_CLASSICAL_IDS,
    MODERN_AUTHORS_NO_DYNASTY,
    clean_spoken_text,
    format_author_for_tts_and_ui,
    is_classical_context,
)

ALLOWED_SPEAKERS: tuple[str, ...] = ("Vivian",)
ALLOWED_ANCHOR_KEYS: tuple[str, ...] = ("Vivian", "Vivian_Poem")
MODERN_FREE_VERSE_IDS: frozenset[str] = frozenset({"pep-g7-076", "pep-g9-070", "pep-g9-052"})
FORBIDDEN_INSTRUCT_WORDS: tuple[str, ...] = (
    "语速偏慢",
    "停顿明显",
    "极其清晰",
    "一字一顿",
    "不要",
    "苍老",
    "老成",
    "低沉浑厚",
    "学者",
    "古朴",
    "俏皮",
)

# Baseline instructions calibrated on tang-143 《蝉》 (Vivian)
VIVIAN_CHAN_EXACT = (
    "以明晰亲和、自然流畅且充满求知感的科普讲述语气朗读，"
    "重难点概念处讲得清楚易懂，语调含笑、充满生机与朝气；"
    "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
)
VIVIAN_SOLEMN_CLOSE = (
    "以明晰亲和、自然流畅且真诚深沉的散文讲述语气朗读，"
    "吐字清楚，语调温和平实、沉静真挚；"
    "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
)

VIVIAN_CLASSICAL_PROSE = (
    "以明晰温润、自然流畅且端雅从容的古文朗读语气读出，"
    "吐字清楚、神韵舒展；"
    "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
)
VIVIAN_CLASSICAL_POEM = (
    "以明晰温润、自然流畅且清雅有韵律的诗词朗诵语气读出，"
    "吐字清楚、意境舒展；"
    "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
)
VIVIAN_CLASSICAL_POEM_COMMENTARY = (
    "以明晰温润、自然流畅且清雅有韵律的诗词朗诵语气读出，"
    "白话解读平滑自然衔接；"
    "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
)
VIVIAN_CLASSICAL_HEROIC = (
    "以明晰清朗、自然流畅且大气舒展的朗诵语气读出，"
    "吐字清楚有力；"
    "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
)
VIVIAN_POEM_VERSE = (
    "以明晰亲和、富有诗意节奏感的古诗朗读语气读出，"
    "按五言二三、七言二二三的节拍轻重有致、朗朗上口，"
    "韵脚清晰自然，语速从容平稳。"
)
VIVIAN_POEM_HEROIC_VERSE = (
    "以明晰清朗、大气舒展且富有诗意节奏感的古诗词朗诵语气读出，"
    "按五言二三、七言二二三的节拍轻重有力、朗朗上口，"
    "韵脚铿锵清晰，语速从容平稳。"
)
VIVIAN_COMMENTARY_PROSE = (
    "以明晰亲和、自然流畅且温和生动的白话讲解语气朗读，"
    "吐字清楚，语调含笑、充满生机与朝气；"
    "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
)
SUBHEADING_INSTRUCT = (
    "以明晰沉稳、端正醒目的章节小标题播报语气读出，"
    "字正腔圆，句尾干脆落稳；"
    "语速从容平稳，富有课文朗诵质感。"
)

# Subtle genre overrides tailored around unified `Vivian`
ID_CURATION: dict[str, tuple[str, str, str]] = {
    "tang-143": (
        "Vivian",
        VIVIAN_CHAN_EXACT,
        "科普美文《蝉》（法布尔），Vivian 基准原版音色与语调",
    ),
    "pep-g4-030": (
        "Vivian",
        VIVIAN_CLASSICAL_PROSE,
        "《世说新语·王戎不取道旁李》，统一采用 Vivian 端雅古文朗读风格",
    ),
    "poem-35": (
        "Vivian",
        VIVIAN_CLASSICAL_POEM,
        "唐诗《春晓》，统一采用 Vivian 清雅诗词朗诵风格",
    ),
    "school-15": (
        "Vivian",
        "以明晰亲和、自然流畅且清新明快的儿童诗语气朗读，"
        "语调含笑、充满生机与朝气；"
        "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。",
        "叶圣陶《小小的船》，采用《蝉》基准 Vivian 清新朗读风格",
    ),
    "pep-g6-007": (
        "Vivian",
        VIVIAN_CLASSICAL_HEROIC,
        "毛泽东《七律·长征》，统一采用 Vivian 清朗舒展朗诵风格",
    ),
    "pep-g9-001": (
        "Vivian",
        VIVIAN_CLASSICAL_HEROIC,
        "毛泽东《沁园春·雪》，统一采用 Vivian 清朗大气朗诵风格",
    ),
    "guwen-1360": (
        "Vivian",
        VIVIAN_CLASSICAL_HEROIC,
        "范仲淹《岳阳楼记》，统一采用 Vivian 舒展朗诵风格",
    ),
    "school-kongyiji": (
        "Vivian",
        VIVIAN_SOLEMN_CLOSE,
        "鲁迅《孔乙己》，采用《蝉》基准 Vivian 沉静真挚叙事",
    ),
    "school-beiying": (
        "Vivian",
        VIVIAN_SOLEMN_CLOSE,
        "朱自清《背影》，采用《蝉》基准 Vivian 温和平实讲述",
    ),
    "school-29": (
        "Vivian",
        VIVIAN_SOLEMN_CLOSE,
        "鲁迅《少年闰土》，采用《蝉》基准 Vivian 真挚讲述",
    ),
}


def _grade_num(grade_tag: str) -> int:
    m = re.search(r"(\d+)", grade_tag or "")
    return int(m.group(1)) if m else 5


def choose_voice_and_instruct(story: dict, body_text: str) -> tuple[str, str, str]:
    """
    Unify all 643 articles on `Vivian` with per-genre instructions closely
    matching `tang-143` 《蝉》.
    """
    sid = story["id"]
    if sid in ID_CURATION:
        sp, inst, reason = ID_CURATION[sid]
        assert sp in ALLOWED_SPEAKERS
        return sp, inst, reason

    cat = story.get("c", "school")
    author = (story.get("a") or "").strip()
    title = (story.get("t") or "").strip()
    g_num = _grade_num(story.get("g", "g5"))

    heroic_kw = any(k in (title + body_text) for k in (
        "边塞", "长征", "英雄", "壮士", "铁马", "沙场", "烽火",
        "万里", "黄河", "长江", "泰山", "壮志", "国耻",
    ))
    sorrow_kw = any(k in (title + body_text) for k in (
        "怀念", "祭", "哀", "悲", "逝", "凄凉", "凋零",
    ))
    has_commentary = "【白话解读】" in body_text or "【译文】" in body_text

    # 1. 古诗 & 文言文 -> 统一使用 Vivian（古雅温润朗诵语气，紧贴《蝉》质感）
    if cat in ("poem", "guwen") or sid in EXTRA_CLASSICAL_IDS:
        speaker = "Vivian"
        if heroic_kw or author in ("毛泽东", "辛弃疾", "曹操", "范仲淹", "文天祥", "岳飞", "陆游"):
            instruct = VIVIAN_CLASSICAL_HEROIC
            reason = f"古诗文雄浑篇目（{author or cat}），Vivian 清朗舒展朗诵"
        elif cat == "poem" or sid == "tang-110":
            instruct = VIVIAN_CLASSICAL_POEM_COMMENTARY if has_commentary else VIVIAN_CLASSICAL_POEM
            reason = f"古诗词篇目（{author or '传统名篇'}），Vivian 清雅有韵朗诵"
        else:
            instruct = VIVIAN_CLASSICAL_PROSE
            reason = f"文言文篇目（{author or '传统名篇'}），Vivian 端雅从容朗读"
        return speaker, instruct, reason

    # 2. 所有非古诗和文言文的文章 -> 统一使用 Vivian（紧贴《蝉》的 instruction 质感）
    speaker = "Vivian"
    if cat == "science":
        instruct = VIVIAN_CHAN_EXACT
        reason = f"科普类篇目（{author or '科普'}），完全沿用《蝉》基准风格"
    elif cat in ("tale", "fable"):
        instruct = (
            "以明晰亲和、自然流畅且生动温暖的故事讲述语气朗读，"
            "语调含笑、充满生机与朝气；"
            "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
        )
        reason = f"童话/寓言故事（{author or cat}），紧贴《蝉》基准明晰自然叙事"
    elif cat == "mengxue":
        instruct = (
            "以明晰亲和、自然流畅且节奏轻快、韵律清晰的启蒙朗读语气读出，"
            "语调含笑、充满生机与朝气；"
            "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
        )
        reason = f"蒙学韵文（{author or '传统启蒙'}），紧贴《蝉》基准明晰朗读"
    elif sorrow_kw and g_num >= 7:
        instruct = VIVIAN_SOLEMN_CLOSE
        reason = f"深沉叙事课文（{g_num}年级/{author or '统编'}），保持《蝉》音色与平稳朗诵质感"
    elif g_num <= 3:
        instruct = (
            "以明晰亲和、自然流畅且清新明快的课文朗读语气读出，"
            "语调含笑、充满生机与朝气；"
            "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
        )
        reason = f"低年级课文（{g_num}年级/{author or '统编'}），紧贴《蝉》基准清新自然朗读"
    elif g_num <= 6:
        instruct = (
            "以明晰亲和、自然流畅且温和生动的散文讲述语气朗读，"
            "语调含笑、充满生机与朝气；"
            "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
        )
        reason = f"中高年级课文（{g_num}年级/{author or '统编'}），紧贴《蝉》基准生动朗读"
    else:
        instruct = (
            "以明晰亲和、自然流畅且从容真挚的散文朗读语气读出，"
            "语调温暖明亮、富有朝气；"
            "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
        )
        reason = f"初中课文精读（{g_num}年级/{author or '统编'}），紧贴《蝉》基准真挚朗诵"

    assert speaker in ALLOWED_SPEAKERS
    return speaker, instruct, reason


def _ensure_terminal_punct(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return ""
    if t[-1] in ("。", "！", "？", "；", ".", "!", "?"):
        return t
    return t + "。"


def _cjk_len(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fa5a-zA-Z0-9]", text or ""))


def _make_group(
    items: list[tuple[int, str]],
    is_poem_lines: bool,
    pause_after: float,
    kind: str = "sentence",
    anchor_key: str = "Vivian",
    instruct: str | None = None,
) -> dict:
    indices = [x[0] for x in items]
    sub_texts = [x[1] for x in items]
    mode = "unit"
    if len(items) > 1:
        mode = "couplet" if is_poem_lines else "block"
    grp = {
        "mode": mode,
        "kind": kind,
        "anchor_key": anchor_key,
        "unit_indices": indices,
        "sub_texts": sub_texts,
        "text": "".join(sub_texts),
        "pause_after": round(pause_after, 3),
    }
    if instruct is not None:
        grp["instruct"] = instruct
    return grp


def build_article_synth_groups(
    opening_units: list[tuple[int, str, str]],
    para_sentence_lists: list[tuple[bool, list[tuple[int, str, str]]]],
    is_poem: bool,
    verse_instruct: str | None = None,
    header_instruct: str | None = None,
    commentary_instruct: str | None = None,
    subheading_instruct: str | None = SUBHEADING_INSTRUCT,
) -> list[dict]:
    """
    With ICL acoustic-anchor continuation locking timbre, pitch, and pace across
    every single TTS call, we synthesize:
    - Title (`标题。`), Author (`作者。`), subheadings, commentary, and prose sentences
      using the `Vivian` prose anchor (`title -> author: 0.62s`, `author -> body: 0.82s`,
      `body -> subheading: 1.08s`, `subheading -> body: 0.92s`).
    - Classical poem verse lines/couplets using `Vivian_Poem` with rhythmic poetic
      pauses (`0.58s` intra-stanza, `0.72s` stanza end) and verse-specific instruct.
    """
    all_groups: list[dict] = []

    n_open = len(opening_units)
    for o_idx, (u_idx, o_kind, sp_t) in enumerate(opening_units):
        if o_idx == 0 and n_open > 1:
            pause_sec = 0.62
        elif o_idx == n_open - 1:
            pause_sec = 0.82
        else:
            pause_sec = 0.62
        all_groups.append(
            _make_group(
                [(u_idx, sp_t)],
                False,
                pause_sec,
                kind=o_kind,
                anchor_key="Vivian",
                instruct=header_instruct,
            )
        )

    in_commentary = False
    for is_sub, p_sents in para_sentence_lists:
        if not p_sents:
            continue
        if is_sub:
            if all_groups:
                prev_kind = all_groups[-1].get("kind")
                if prev_kind == "sentence":
                    all_groups[-1]["pause_after"] = 1.08
                elif prev_kind == "subheading":
                    all_groups[-1]["pause_after"] = 0.72
            n = len(p_sents)
            for idx_in_p, (u_idx, _, sp_t) in enumerate(p_sents):
                is_last = (idx_in_p == n - 1)
                all_groups.append(
                    _make_group(
                        [(u_idx, sp_t)],
                        False,
                        0.92 if is_last else 0.42,
                        kind="subheading",
                        anchor_key="Vivian",
                        instruct=subheading_instruct,
                    )
                )
            continue

        if p_sents[0][1].strip().startswith("【"):
            in_commentary = True

        if is_poem and not in_commentary:
            i = 0
            n = len(p_sents)
            while i < n:
                u_idx, raw_t, sp_t = p_sents[i]
                if (
                    i + 1 < n
                    and _cjk_len(sp_t) <= 14
                    and raw_t.rstrip().endswith(("，", "、", "；"))
                    and _cjk_len(p_sents[i + 1][2]) <= 14
                ):
                    pair = [(u_idx, sp_t), (p_sents[i + 1][0], p_sents[i + 1][2])]
                    i += 2
                    if (
                        i < n
                        and p_sents[i - 1][1].rstrip().endswith(("，", "、"))
                        and _cjk_len(p_sents[i][2]) <= 10
                        and sum(_cjk_len(x[1]) for x in pair) + _cjk_len(p_sents[i][2]) <= 28
                    ):
                        pair.append((p_sents[i][0], p_sents[i][2]))
                        i += 1
                    all_groups.append(
                        _make_group(
                            pair,
                            True,
                            0.72 if i == n else 0.58,
                            kind="sentence",
                            anchor_key="Vivian_Poem",
                            instruct=verse_instruct,
                        )
                    )
                else:
                    all_groups.append(
                        _make_group(
                            [(u_idx, sp_t)],
                            False,
                            0.72 if i == n - 1 else 0.58,
                            kind="sentence",
                            anchor_key="Vivian_Poem",
                            instruct=verse_instruct,
                        )
                    )
                    i += 1
        else:
            n = len(p_sents)
            prose_inst = commentary_instruct if (is_poem and in_commentary) else None
            for idx_in_p, (u_idx, _, sp_t) in enumerate(p_sents):
                is_para_end = (idx_in_p == n - 1)
                all_groups.append(
                    _make_group(
                        [(u_idx, sp_t)],
                        False,
                        0.68 if is_para_end else 0.42,
                        kind="sentence",
                        anchor_key="Vivian",
                        instruct=prose_inst,
                    )
                )

    if all_groups:
        all_groups[-1]["pause_after"] = 0.08
    return all_groups


def compute_article_content_hash(
    speaker: str,
    instruct: str,
    units: list[dict],
    synth_groups: list[dict],
) -> str:
    """Compute a 16-char SHA-256 hex digest for canonical article synthesis inputs."""
    payload = {
        "speaker": speaker,
        "instruct": instruct,
        "units": units,
        "synth_groups": synth_groups,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def load_segments() -> dict:
    raw = SEGMENTS_JS_PATH.read_text(encoding="utf-8")
    return json.loads(raw[raw.find("{") : raw.rfind("}") + 1])


def build_voice_plan(write_file: bool = True) -> dict:
    corpus = load_corpus()
    segs = load_segments()

    articles_out: dict[str, dict] = {}
    speaker_counter: Counter = Counter()
    group_mode_counter: Counter = Counter()
    anchor_group_counter: Counter = Counter()

    for story in corpus:
        sid = story["id"]
        seg = segs.get(sid)
        if not seg:
            raise ValueError(f"Missing segment entry for {sid}")

        cat = story.get("c", "school")
        vol = story.get("v", "")
        slug = VOLUME_TO_SLUG.get(vol, "")

        title_raw = "".join(seg["title"]["words"])
        title_spoken = _ensure_terminal_punct(clean_spoken_text(title_raw, is_title=True))

        units: list[dict] = [
            {
                "idx": 0,
                "kind": "title",
                "display": title_raw,
                "spoken": title_spoken,
            }
        ]
        opening_units: list[tuple[int, str, str]] = [(0, "title", title_spoken)]

        author_obj = seg.get("author")
        author_raw = "".join(author_obj["words"]).strip() if (author_obj and author_obj.get("words")) else None
        author_display, author_spoken_base = format_author_for_tts_and_ui(author_raw, cat, sid)
        author_spoken = _ensure_terminal_punct(author_spoken_base) if author_spoken_base else None
        if author_raw and author_spoken:
            units.append({
                "idx": 1,
                "kind": "author",
                "display": author_display,
                "spoken": author_spoken,
            })
            opening_units.append((1, "author", author_spoken))

        cur_idx = len(units)
        paras = seg.get("paragraphs", [])
        body_chars: list[str] = []
        para_sentence_lists: list[tuple[bool, list[tuple[int, str, str]]]] = []

        for p_idx, p_obj in enumerate(paras):
            is_sub = (p_obj.get("role") == "subheading")
            p_sents_info: list[tuple[int, str, str]] = []
            for s_obj in p_obj.get("sentences", []):
                words = s_obj.get("words") or []
                if not words:
                    continue
                raw_sent = "".join(words)
                if is_sub:
                    sp_sent = _ensure_terminal_punct(clean_spoken_text(raw_sent, is_title=True))
                else:
                    sp_sent = clean_spoken_text(raw_sent, is_title=False)
                if not sp_sent:
                    sp_sent = raw_sent
                units.append({
                    "idx": cur_idx,
                    "kind": "subheading" if is_sub else "sentence",
                    "para_idx": p_idx,
                    "display": raw_sent,
                    "spoken": sp_sent,
                })
                p_sents_info.append((cur_idx, raw_sent, sp_sent))
                body_chars.append(raw_sent)
                cur_idx += 1
            if p_sents_info:
                para_sentence_lists.append((is_sub, p_sents_info))

        speaker, instruct, reason = choose_voice_and_instruct(story, "".join(body_chars))
        speaker_counter[speaker] += 1

        is_classical_poem = (cat == "poem" or sid == "tang-110") and sid not in MODERN_FREE_VERSE_IDS
        if is_classical_poem:
            v_inst = VIVIAN_POEM_HEROIC_VERSE if instruct == VIVIAN_CLASSICAL_HEROIC else VIVIAN_POEM_VERSE
            synth_groups = build_article_synth_groups(
                opening_units=opening_units,
                para_sentence_lists=para_sentence_lists,
                is_poem=True,
                verse_instruct=v_inst,
                header_instruct=VIVIAN_CLASSICAL_PROSE,
                commentary_instruct=VIVIAN_COMMENTARY_PROSE,
            )
        else:
            synth_groups = build_article_synth_groups(
                opening_units=opening_units,
                para_sentence_lists=para_sentence_lists,
                is_poem=False,
            )

        for g in synth_groups:
            group_mode_counter[g["mode"]] += 1
            anchor_group_counter[g["anchor_key"]] += 1

        content_hash = compute_article_content_hash(speaker, instruct, units, synth_groups)

        articles_out[sid] = {
            "id": sid,
            "title": title_raw,
            "author_raw": author_raw,
            "author_display": author_display,
            "author_spoken": author_spoken,
            "volume": vol,
            "slug": slug,
            "grade": story.get("g", ""),
            "category": cat,
            "speaker": speaker,
            "instruct": instruct,
            "reason": reason,
            "content_hash": content_hash,
            "units": units,
            "synth_groups": synth_groups,
        }

    plan_doc = {
        "version": 2,
        "allowed_speakers": list(ALLOWED_SPEAKERS),
        "allowed_anchor_keys": list(ALLOWED_ANCHOR_KEYS),
        "total_articles": len(articles_out),
        "speaker_distribution": dict(speaker_counter),
        "anchor_group_counts": dict(anchor_group_counter),
        "synth_group_counts": {
            "unit": group_mode_counter.get("unit", 0),
            "couplet": group_mode_counter.get("couplet", 0),
            "block": group_mode_counter.get("block", 0),
            "total": sum(group_mode_counter.values()),
        },
        "articles": articles_out,
    }

    if write_file:
        VOICE_PLAN_PATH.parent.mkdir(parents=True, exist_ok=True)
        VOICE_PLAN_PATH.write_text(
            json.dumps(plan_doc, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return plan_doc


def _check_instruct_text(sid: str, label: str, inst: str, errors: list[str]) -> None:
    for bad in FORBIDDEN_INSTRUCT_WORDS:
        if bad in inst:
            errors.append(f"{sid}: {label} 包含干扰词汇 '{bad}'")


def verify_voice_plan(plan_doc: dict | None = None) -> list[str]:
    corpus = load_corpus()
    segs = load_segments()
    if plan_doc is None:
        plan_doc = json.loads(VOICE_PLAN_PATH.read_text(encoding="utf-8"))

    errors: list[str] = []
    articles = plan_doc.get("articles", {})
    if len(articles) != len(corpus):
        errors.append(f"篇目数不匹配: corpus={len(corpus)} vs plan={len(articles)}")

    for story in corpus:
        sid = story["id"]
        if sid not in articles:
            errors.append(f"缺失篇目: {sid}")
            continue
        entry = articles[sid]
        seg = segs[sid]
        cat = story.get("c", "school")

        if entry.get("speaker") != "Vivian":
            errors.append(f"{sid}: 音色应为 Vivian，实际 {entry.get('speaker')!r}")

        inst = entry.get("instruct") or ""
        if not inst:
            errors.append(f"{sid}: 缺少 instruct")
        else:
            _check_instruct_text(sid, "instruct", inst, errors)

        ch = entry.get("content_hash")
        if not isinstance(ch, str) or len(ch) != 16:
            errors.append(f"{sid}: content_hash 无效或缺失: {ch!r}")

        has_author = bool(seg.get("author") and seg["author"].get("words"))
        expected_units = 1 + (1 if has_author else 0) + sum(
            1 for p in seg.get("paragraphs", []) for s in p.get("sentences", []) if s.get("words")
        )
        units = entry.get("units", [])
        if len(units) != expected_units:
            errors.append(f"{sid}: units 数量 {len(units)} != 期望 {expected_units}")

        for u_i, u in enumerate(units):
            if u.get("idx") != u_i:
                errors.append(f"{sid}: unit idx 不连续: {u.get('idx')} != {u_i}")
            if not (u.get("spoken") or "").strip():
                errors.append(f"{sid}: unit[{u_i}] spoken 为空")

        groups = entry.get("synth_groups", [])
        for g_i, g in enumerate(groups):
            ak = g.get("anchor_key")
            if ak not in ALLOWED_ANCHOR_KEYS:
                errors.append(f"{sid}: synth_groups[{g_i}] anchor_key 非法: {ak!r}")
            g_inst = g.get("instruct")
            if g_inst is not None:
                _check_instruct_text(sid, f"synth_groups[{g_i}].instruct", g_inst, errors)

        flat_indices = [idx for g in groups for idx in g.get("unit_indices", [])]
        if flat_indices != list(range(len(units))):
            errors.append(f"{sid}: synth_groups 覆盖索引不匹配 {flat_indices} != 0..{len(units)-1}")

        sub_para_indices = {
            p_idx for p_idx, p in enumerate(seg.get("paragraphs", [])) if p.get("role") == "subheading"
        }
        sub_unit_indices = {
            u["idx"] for u in units if u.get("para_idx") in sub_para_indices
        }
        for u in units:
            if u["idx"] in sub_unit_indices and u.get("kind") != "subheading":
                errors.append(f"{sid}: unit[{u['idx']}] 属于小标题段落但 kind={u.get('kind')!r}")
        for g in groups:
            if any(idx in sub_unit_indices for idx in g.get("unit_indices", [])):
                if g.get("kind") != "subheading" or g.get("anchor_key") != "Vivian":
                    errors.append(f"{sid}: 小标题合成组配置异常: {g}")

        if sid in MODERN_FREE_VERSE_IDS:
            bad_aks = {g.get("anchor_key") for g in groups} - {"Vivian"}
            if bad_aks:
                errors.append(f"{sid}: 现代自由诗应仅使用 Vivian 锚点，实际含 {sorted(bad_aks)}")

        # Dynasty check for classical articles
        if is_classical_context(sid, cat) and has_author:
            au_raw = "".join(seg["author"]["words"]).strip()
            if (
                au_raw not in MODERN_AUTHORS_NO_DYNASTY
                and au_raw not in CLASSICAL_BOOK_SOURCES
                and au_raw not in ANCIENT_AUTHOR_DYNASTY
            ):
                errors.append(f"{sid}: 古诗文作者 '{au_raw}' 缺少朝代/典籍映射")
            if au_raw in MODERN_AUTHORS_NO_DYNASTY and not (entry.get("author_spoken") or "").startswith(au_raw):
                errors.append(f"{sid}: 现代诗人 '{au_raw}' 不应被误加朝代")

    p35 = articles.get("poem-35")
    if p35:
        u_anchor: dict[int, str | None] = {}
        for g in p35.get("synth_groups", []):
            for idx in g.get("unit_indices", []):
                u_anchor[idx] = g.get("anchor_key")
        for idx in (0, 1):
            if u_anchor.get(idx) != "Vivian":
                errors.append(f"poem-35: unit[{idx}] 应使用 Vivian 锚点，实际 {u_anchor.get(idx)!r}")
        if len(u_anchor) != 6:
            errors.append(f"poem-35: 应有 6 个单元（无白话译文），实际 {len(u_anchor)}")
        for idx in (2, 3, 4, 5):
            if u_anchor.get(idx) != "Vivian_Poem":
                errors.append(f"poem-35: unit[{idx}] 应使用 Vivian_Poem 锚点，实际 {u_anchor.get(idx)!r}")

    return errors


def main() -> None:
    corpus_len = len(load_corpus())
    parser = argparse.ArgumentParser(description=f"Build & verify {corpus_len}-article Qwen3-TTS voice plan")
    parser.add_argument("--verify", action="store_true", help="Verify generated plan invariants")
    args = parser.parse_args()

    plan_doc = build_voice_plan(write_file=True)
    print(f"[PLAN] 已生成 {VOICE_PLAN_PATH}")
    print(f"       总篇数: {plan_doc['total_articles']} | 音色分布: {plan_doc['speaker_distribution']}")
    print(f"       锚点分布: {plan_doc['anchor_group_counts']} | 合成组统计: {plan_doc['synth_group_counts']}")

    if args.verify:
        errs = verify_voice_plan(plan_doc)
        if errs:
            print(f"[FAIL] 校验失败 ({len(errs)} 处错误):", file=sys.stderr)
            for e in errs[:30]:
                print("  -", e, file=sys.stderr)
            sys.exit(1)
        print(f"[PASS] {corpus_len} 篇配音计划校验 100% 通过（全覆盖、全库统一使用 Vivian 纯正普通话音色、朝代与句子索引 1:1 对齐）")


if __name__ == "__main__":
    main()
