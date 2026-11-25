# -*- coding: utf-8 -*-
"""
pipeline/build_strokes.py

Rebuilds `starread_data/strokes.js` from MakeMeAHanzi (`dictionary.txt` + `graphics.txt`),
covering all characters in `corpus.js`, `segments.js`, `quotes.js`, plus GB2312 Level 1 & 2,
with recursive IDS radical stroke matching and verified manual overrides.

Usage:
  py -3.12 pipeline/build_strokes.py
"""
from __future__ import annotations

import collections
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT_DIR / ".cache" / "makemeahanzi"
DICT_CACHE = CACHE_DIR / "dictionary.txt"
GRAPHICS_CACHE = CACHE_DIR / "graphics.txt"

CORPUS_JS_PATH = ROOT_DIR / "starread_data" / "corpus.js"
SEGMENTS_JS_PATH = ROOT_DIR / "starread_data" / "segments.js"
QUOTES_JS_PATH = ROOT_DIR / "starread_data" / "quotes.js"
STROKES_JS_PATH = ROOT_DIR / "starread_data" / "strokes.js"

DICT_URL = "https://raw.githubusercontent.com/skishore/makemeahanzi/master/dictionary.txt"
GRAPHICS_URL = "https://raw.githubusercontent.com/skishore/makemeahanzi/master/graphics.txt"

# Synchronized with index.html SINGLE_COMPONENT_CHARS (GF 0013-2009 + standalone Kangxi radicals)
SINGLE_COMPONENT_CHARS = set(
    "一乙二十丁厂七卜八人入儿匕几九刁了刀力乃又三干于工土士才下寸大丈与万上小口山巾千川个夕久么凡丸及广亡门丫义之尸己已巳弓子卫也女刃飞习叉马乡丰王开井天夫无云专丐木五不犬太歹尤车巨牙屯戈互瓦止少曰日中贝内水见午牛手气毛壬升夭长片斤爪父月氏勿丹乌六文方火为斗户心尺丑巴办予书玉未末击正甘世本术丙石戊龙平东卡凸凹业目且甲申电田由史央冉皿四生矢失乍禾丘白斥瓜乎用甩乐匆册鸟主立半头必永民弗出矛母耳亚臣吏再西百而页夹夷虫曲肉年朱臼自血囟舟亦衣产亥羊米州农严求甫更束两酉来卤里串我身囱言羌弟事雨果垂秉肃隶承革柬面重鬼禹首兼象鼠乒乓南北反乏毋乞孑丱廿兆尹曳亏兔禺兀"
    "鱼舌牙皮豆谷豸至龟韦缶黾示角麻鹿鼻齿麦鼎高黑香黄音金食骨首羽老辛辰隹行色赤鼓青走足身车酉里长雨非面革飞风鸟鱼龙齐支耒乖"
    "比竹网欠玄穴邑韭黍聿鬲弋卅"
)

IDC_ARITY = {
    "⿰": 2, "⿱": 2, "⿲": 3, "⿳": 3,
    "⿴": 2, "⿵": 2, "⿶": 2, "⿷": 2,
    "⿸": 2, "⿹": 2, "⿺": 2, "⿻": 2,
}

# Radical equivalence classes (canonical radical -> possible IDS leaf variants)
RAD_VARIANTS: dict[str, set[str]] = {
    "人": {"人", "亻", "𠆢", "入"},
    "亻": {"人", "亻", "𠆢"},
    "刀": {"刀", "刂", "⺈"},
    "刂": {"刀", "刂"},
    "水": {"水", "氵", "氺"},
    "氵": {"水", "氵", "氺"},
    "手": {"手", "扌", "龵"},
    "扌": {"手", "扌", "龵"},
    "心": {"心", "忄", "⺗"},
    "忄": {"心", "忄", "⺗"},
    "火": {"火", "灬"},
    "灬": {"火", "灬"},
    "犬": {"犬", "犭"},
    "犭": {"犬", "犭"},
    "玉": {"玉", "王", "⺩"},
    "王": {"玉", "王", "⺩"},
    "示": {"示", "礻", "⺬"},
    "礻": {"示", "礻", "⺬"},
    "衣": {"衣", "衤"},
    "衤": {"衣", "衤"},
    "艸": {"艸", "艹", "⺿", "⻀"},
    "艹": {"艸", "艹", "⺿", "⻀"},
    "辵": {"辵", "辶", "⻌", "⻍"},
    "辶": {"辵", "辶", "⻌", "⻍"},
    "阜": {"阜", "阝", "⻖"},
    "邑": {"邑", "阝", "⻏"},
    "阝": {"阜", "邑", "阝", "⻖", "⻏"},
    "言": {"言", "讠", "訁"},
    "讠": {"言", "讠", "訁"},
    "糸": {"糸", "纟", "糹", "幺"},
    "纟": {"糸", "纟", "糹"},
    "金": {"金", "钅", "釒"},
    "钅": {"金", "钅", "釒"},
    "食": {"食", "饣", "飠", "𩙿"},
    "饣": {"食", "饣", "飠"},
    "肉": {"肉", "月", "⺼"},
    "月": {"月", "肉", "⺼"},
    "⺼": {"月", "肉", "⺼"},
    "攴": {"攴", "攵"},
    "攵": {"攴", "攵"},
    "竹": {"竹", "⺮", "𥫗"},
    "⺮": {"竹", "⺮", "𥫗"},
    "足": {"足", "⻊", "𧾷"},
    "⻊": {"足", "⻊", "𧾷"},
    "牛": {"牛", "牜", "⺧"},
    "牜": {"牛", "牜", "⺧"},
    "网": {"网", "罒", "⺳", "⺲"},
    "罒": {"网", "罒", "⺳", "⺲"},
    "小": {"小", "⺌", "⺍"},
    "⺌": {"小", "⺌", "⺍"},
    "八": {"八", "丷"},
    "丷": {"八", "丷"},
    "虎": {"虎", "虍"},
    "虍": {"虎", "虍"},
    "老": {"老", "耂"},
    "耂": {"老", "耂"},
    "爪": {"爪", "爫", "⺤"},
    "爫": {"爪", "爫", "⺤"},
    "羊": {"羊", "⺶", "⺷"},
    "襾": {"襾", "西", "覀"},
    "西": {"襾", "西", "覀"},
    "覀": {"襾", "西", "覀"},
    "曰": {"曰", "日"},
    "日": {"日", "曰"},
    "巛": {"巛", "川", "巜"},
    "母": {"母", "毋", "⺟"},
    "毋": {"毋", "母"},
    "尢": {"尢", "尤", "尣"},
    "尤": {"尢", "尤", "尣"},
    "夊": {"夊", "夂"},
    "夂": {"夊", "夂"},
    "釆": {"釆", "爫", "爪"},
    "见": {"见", "見"},
    "贝": {"贝", "貝"},
    "车": {"车", "車"},
    "马": {"马", "馬"},
    "鱼": {"鱼", "魚"},
    "鸟": {"鸟", "鳥"},
    "页": {"页", "頁"},
    "风": {"风", "風"},
    "门": {"门", "門"},
    "韦": {"韦", "韋"},
    "齿": {"齿", "齒"},
    "麦": {"麦", "麥"},
    "齐": {"齐", "齊"},
    "龙": {"龙", "龍"},
    "龟": {"龟", "龜"},
    "长": {"长", "長", "镸"},
    "青": {"青", "靑"},
    "户": {"户", "戶", "戸"},
    "卩": {"卩", "㔾"},
    "廴": {"廴", "辶"},
}

# Verified manual overrides against MakeMeAHanzi graphics.txt stroke medians
MANUAL_RAD_OVERRIDES: dict[str, list[int]] = {
    "修": [0, 1],             # 亻 in 攸
    "倏": [0, 1],             # 亻 in 攸
    "尝": [0, 1, 2],          # ⺌ on top
    "载": [3, 4, 5, 6],       # 车 (Xinhua simplified radical)
    "并": [0, 1],             # 丷 on top
    "举": [0, 1, 2],          # top three strokes
    "丧": [0, 1],             # 十 on top
    "率": [0, 1, 2, 3, 4],    # 玄 (亠 + 幺)
    "兹": [0, 1, 2],          # top 艹-variant (丷 + 一)
    "冒": [4, 5, 6, 7, 8],    # 目 on bottom
    "冕": [0, 1, 2, 3],       # 冃 on top
    "啰": [0, 1, 2],          # 口 on left
    "睾": [1, 2, 3, 4, 5],    # 罒/目-shaped top frame in 血
}


def ensure_cached(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    print(f"[DOWNLOAD] {url} -> {dest}", flush=True)
    urllib.request.urlretrieve(url, tmp)
    os.replace(tmp, dest)


def load_js_json(path: Path):
    text = path.read_text(encoding="utf-8")
    idx = text.find("=")
    if idx == -1:
        raise ValueError(f"Missing '=' in {path}")
    s = text[idx + 1 :].strip()
    if s.endswith(";"):
        s = s[:-1]
    return json.loads(s)


def collect_target_chars() -> tuple[set[str], set[str]]:
    corpus_chars: set[str] = set()

    def add_text(t: str | None) -> None:
        if not t:
            return
        for ch in t:
            if "\u4e00" <= ch <= "\u9fa5":
                corpus_chars.add(ch)

    if CORPUS_JS_PATH.exists():
        for st in load_js_json(CORPUS_JS_PATH):
            add_text(st.get("t"))
            add_text(st.get("x"))

    if SEGMENTS_JS_PATH.exists():
        for seg in load_js_json(SEGMENTS_JS_PATH).values():
            title = seg.get("title") or {}
            add_text("".join(title.get("words") or []))
            for p in seg.get("paragraphs") or []:
                for s in p.get("sentences") or []:
                    add_text("".join(s.get("words") or []))

    if QUOTES_JS_PATH.exists():
        quotes = load_js_json(QUOTES_JS_PATH)
        if isinstance(quotes, list):
            for q in quotes:
                if isinstance(q, dict):
                    for v in q.values():
                        if isinstance(v, str):
                            add_text(v)

    gb_chars: set[str] = set()
    for b1 in range(0xB0, 0xF8):
        for b2 in range(0xA1, 0xFF):
            try:
                ch = bytes([b1, b2]).decode("gb2312")
                if "\u4e00" <= ch <= "\u9fa5":
                    gb_chars.add(ch)
            except UnicodeDecodeError:
                pass

    return corpus_chars, corpus_chars | gb_chars


def parse_ids(s: str):
    idx = 0

    def helper():
        nonlocal idx
        if idx >= len(s):
            return None
        ch = s[idx]
        idx += 1
        if ch in IDC_ARITY:
            return (ch, [helper() for _ in range(IDC_ARITY[ch])])
        return ch

    return helper()


def iter_leaves(tree, prefix: tuple[int, ...] = ()):
    if tree is None:
        return
    if isinstance(tree, str):
        yield (list(prefix), tree)
        return
    _op, children = tree
    for i, c in enumerate(children):
        yield from iter_leaves(c, prefix + (i,))


def resolve_radical_indices(
    ch: str,
    mmah_dict: dict[str, dict],
    target_rad: str | None = None,
    depth: int = 0,
) -> list[int]:
    if (depth == 0 and ch in SINGLE_COMPONENT_CHARS) or depth > 4 or ch not in mmah_dict:
        return []

    if depth == 0 and ch in MANUAL_RAD_OVERRIDES:
        return list(MANUAL_RAD_OVERRIDES[ch])

    d = mmah_dict[ch]
    rad = target_rad if target_rad is not None else d.get("radical")
    decomp = d.get("decomposition") or ""
    matches = d.get("matches") or []
    if not rad or not decomp or decomp == "？" or not matches:
        return []

    if depth > 0 and rad == "亻":
        # Avoid matching standalone 人 inside unrelated components (e.g. 倏 = ⿸攸犬)
        tset = {"亻"}
    elif depth > 0 and rad == "冂":
        # Avoid matching 冂 inside 日/目
        tset = set()
    else:
        tset = RAD_VARIANTS.get(rad, {rad})

    tree = parse_ids(decomp)
    leaves = list(iter_leaves(tree))

    # 1. Direct leaf match
    if tset:
        for path, leaf in leaves:
            if leaf in tset:
                idxs = [i for i, m in enumerate(matches) if m is not None and m[: len(path)] == path]
                if idxs and len(idxs) < len(matches):
                    return idxs

    # 2. Recursive sub-component resolution
    for path, leaf in leaves:
        if leaf == ch or leaf not in mmah_dict:
            continue
        if depth > 0 and rad == "冂" and leaf in {"日", "目"}:
            continue
        sub_idxs = [i for i, m in enumerate(matches) if m is not None and m[: len(path)] == path]
        sub_matches = mmah_dict[leaf].get("matches") or []
        if len(sub_idxs) > 0 and len(sub_idxs) == len(sub_matches):
            sub_r = resolve_radical_indices(leaf, mmah_dict, target_rad=rad, depth=depth + 1)
            if sub_r:
                mapped = [sub_idxs[k] for k in sub_r]
                if 0 < len(mapped) < len(matches):
                    return mapped

    return []


_PATH_TOK_RE = re.compile(r"[MLQCZ]|-?\d+(?:\.\d+)?")
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def compact_svg_path(raw_path: str) -> str:
    tokens = _PATH_TOK_RE.findall(raw_path)
    out: list[str] = []
    last_cmd: str | None = None
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in "MLQCZ":
            cmd = tok
            i += 1
            if cmd == "Z":
                out.append("Z")
                last_cmd = "Z"
                continue
            n_args = 2 if cmd in "ML" else (4 if cmd == "Q" else 6)
            args = tokens[i : i + n_args]
            i += n_args
            if cmd == last_cmd and cmd in "LQC":
                if args and not args[0].startswith("-"):
                    out.append(" " + " ".join(args))
                else:
                    out.append(" ".join(args))
            else:
                out.append(cmd + " ".join(args))
                last_cmd = cmd
        else:
            i += 1
    res = "".join(out).replace(" -", "-")
    # Lossless invariant check for index.html minY/maxY numeric parser
    if _NUM_RE.findall(res) != _NUM_RE.findall(raw_path):
        raise ValueError(f"Path compaction changed numeric tokens:\n  raw: {raw_path}\n  new: {res}")
    return res


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def build_strokes() -> None:
    ensure_cached(DICT_URL, DICT_CACHE)
    ensure_cached(GRAPHICS_URL, GRAPHICS_CACHE)

    mmah_dict: dict[str, dict] = {}
    with DICT_CACHE.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                mmah_dict[d["character"]] = d

    corpus_chars, target_chars = collect_target_chars()

    mmah_strokes: dict[str, list[str]] = {}
    with GRAPHICS_CACHE.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                ch = d["character"]
                if ch in target_chars:
                    mmah_strokes[ch] = d["strokes"]

    out_map: dict[str, dict] = {}
    stats = collections.Counter()

    for ch in sorted(target_chars):
        raw_strokes = mmah_strokes.get(ch)
        if not raw_strokes:
            stats["missing_graphics"] += 1
            continue
        comp_strokes = [compact_svg_path(p) for p in raw_strokes]
        r = resolve_radical_indices(ch, mmah_dict)

        # Strict schema & range checks
        if not comp_strokes:
            raise ValueError(f"Empty strokes for {ch}")
        if r != sorted(set(r)):
            raise ValueError(f"Unsorted/duplicate radical indices for {ch}: {r}")
        if any(idx < 0 or idx >= len(comp_strokes) for idx in r):
            raise ValueError(f"Out-of-range radical indices for {ch}: {r} (len={len(comp_strokes)})")
        if len(r) >= len(comp_strokes):
            raise ValueError(f"All strokes marked as radical for {ch}: {r}")

        out_map[ch] = {"s": comp_strokes, "r": r}
        if ch in SINGLE_COMPONENT_CHARS:
            stats["single"] += 1
        elif r:
            stats["has_radical"] += 1
        else:
            stats["compound_empty_r"] += 1

    js_text = "window.STARREAD_STROKES = " + json.dumps(out_map, ensure_ascii=False, separators=(",", ":")) + ";\n"
    atomic_write_text(STROKES_JS_PATH, js_text)

    corpus_in = sum(1 for ch in corpus_chars if ch in out_map)
    corpus_non_single = [ch for ch in corpus_chars if ch not in SINGLE_COMPONENT_CHARS]
    corpus_non_single_with_r = sum(1 for ch in corpus_non_single if out_map.get(ch, {}).get("r"))
    corpus_missing = sorted(ch for ch in corpus_chars if ch not in out_map)

    size_mb = STROKES_JS_PATH.stat().st_size / (1024 * 1024)
    print(f"[BUILD] Wrote {STROKES_JS_PATH} ({len(out_map)} chars, {size_mb:.2f} MB)")
    print(f"[STATS] single={stats['single']}, has_radical={stats['has_radical']}, compound_empty_r={stats['compound_empty_r']}, missing_graphics={stats['missing_graphics']}")
    print(f"[CORPUS] chars={corpus_in}/{len(corpus_chars)} ({corpus_in/len(corpus_chars)*100:.2f}%), non-single with r={corpus_non_single_with_r}/{len(corpus_non_single)}")
    print(f"[CORPUS] missing ({len(corpus_missing)}): {''.join(corpus_missing)}")


if __name__ == "__main__":
    build_strokes()
