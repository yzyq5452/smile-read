# -*- coding: utf-8 -*-
"""
pipeline/tts/aligner.py
Local forced aligner for short poem couplets (`mode == "couplet"`) using the
cached `faster-whisper-small` CPU model + monotonic Needleman-Wunsch DP +
10ms RMS silence-valley boundary snapping.

Zero extra API cost, zero GPU VRAM overhead (runs on CPU INT8).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Iterable

try:
    from pipeline.tts import _env  # noqa: F401
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
    from pipeline.tts import _env  # noqa: F401
import numpy as np

# Compact Traditional -> Simplified fallback map for classical poetry chars
_T2S_MAP = str.maketrans({
    "鳥": "鸟", "風": "风", "雲": "云", "書": "书", "見": "见", "長": "长",
    "門": "门", "開": "开", "關": "关", "時": "时", "來": "来", "東": "东",
    "馬": "马", "魚": "鱼", "飛": "飞", "花": "花", "葉": "叶", "草": "草",
    "無": "无", "為": "为", "與": "与", "於": "于", "萬": "万", "千": "千",
    "裡": "里", "裏": "里", "後": "后", "發": "发", "髮": "发", "聲": "声",
    "聽": "听", "說": "说", "語": "语", "詩": "诗", "詞": "词", "畫": "画",
    "國": "国", "愛": "爱", "華": "华", "龍": "龙", "鳳": "凤", "樓": "楼",
    "臺": "台", "橋": "桥", "江": "江", "河": "河", "湖": "湖", "海": "海",
    "陽": "阳", "陰": "阴", "雪": "雪", "霜": "霜", "露": "露", "霧": "雾",
    "曉": "晓", "處": "处", "聞": "闻", "啼": "啼", "落": "落", "知": "知",
    "多": "多", "少": "少", "春": "春", "眠": "眠", "覺": "觉", "夜": "夜",
    "歸": "归", "盡": "尽", "窮": "穷", "遠": "远", "近": "近", "高": "高",
    "低": "低", "紅": "红", "綠": "绿", "藍": "蓝", "黃": "黄", "白": "白",
    "黑": "黑", "青": "青", "銀": "银", "金": "金", "玉": "玉", "鐵": "铁",
    "劍": "剑", "弓": "弓", "箭": "箭", "戰": "战", "軍": "军", "將": "将",
    "帥": "帅", "師": "师", "學": "学", "習": "习", "問": "问", "思": "思",
    "憶": "忆", "懷": "怀", "憂": "忧", "樂": "乐", "歡": "欢", "笑": "笑",
    "淚": "泪", "哭": "哭", "悲": "悲", "愁": "愁", "怨": "怨", "恨": "恨",
    "夢": "梦", "醒": "醒", "醉": "醉", "酒": "酒", "茶": "茶", "飯": "饭",
    "衣": "衣", "裳": "裳", "車": "车", "船": "船", "舟": "舟", "帆": "帆",
    "浪": "浪", "波": "波", "濤": "涛", "溪": "溪", "泉": "泉", "淵": "渊",
    "嶽": "岳", "嶺": "岭", "峯": "峰", "峰": "峰", "樹": "树", "林": "林",
    "松": "松", "竹": "竹", "梅": "梅", "蘭": "兰", "菊": "菊", "荷": "荷",
    "蓮": "莲", "柳": "柳", "楊": "杨", "桃": "桃", "李": "李", "杏": "杏",
    "桑": "桑", "麻": "麻", "麥": "麦", "稻": "稻", "禾": "禾", "穀": "谷",
    "歲": "岁", "年": "年", "節": "节", "氣": "气", "節": "节", "晝": "昼",
    "幾": "几", "誰": "谁", "何": "何", "豈": "岂", "焉": "焉", "哉": "哉",
    "矣": "矣", "乎": "乎", "兮": "兮", "爾": "尔", "汝": "汝", "吾": "吾",
    "餘": "余", "余": "余", "眾": "众", "獨": "独", "雙": "双", "兩": "两",
    "對": "对", "邊": "边", "頭": "头", "面": "面", "眼": "眼", "耳": "耳",
    "口": "口", "手": "手", "足": "足", "心": "心", "身": "身", "體": "体",
    "骨": "骨", "肉": "肉", "血": "血", "氣": "气", "神": "神", "靈": "灵",
    "聖": "圣", "賢": "贤", "君": "君", "臣": "臣", "父": "父", "母": "母",
    "兄": "兄", "弟": "弟", "姊": "姐", "妹": "妹", "妻": "妻", "子": "子",
    "孫": "孙", "兒": "儿", "童": "童", "翁": "翁", "叟": "叟", "客": "客",
    "友": "友", "朋": "朋", "鄰": "邻", "鄉": "乡", "村": "村", "鎮": "镇",
    "城": "城", "市": "市", "都": "都", "京": "京", "宮": "宫", "殿": "殿",
    "廟": "庙", "寺": "寺", "鐘": "钟", "鼓": "鼓", "琴": "琴", "瑟": "瑟",
    "簫": "箫", "笛": "笛", "歌": "歌", "舞": "舞", "曲": "曲", "調": "调",
    "響": "响", "音": "音", "韻": "韵", "影": "影", "光": "光", "明": "明",
    "暗": "暗", "清": "清", "濁": "浊", "寒": "寒", "暖": "暖", "熱": "热",
    "涼": "凉", "溫": "温", "輕": "轻", "重": "重", "深": "深", "淺": "浅",
    "寬": "宽", "窄": "窄", "圓": "圆", "方": "方", "直": "直", "曲": "曲",
    "新": "新", "舊": "旧", "古": "古", "今": "今", "早": "早", "晚": "晚",
    "遲": "迟", "速": "速", "快": "快", "慢": "慢", "急": "急", "緩": "缓",
    "靜": "静", "動": "动", "立": "立", "行": "行", "走": "走", "跑": "跑",
    "跳": "跳", "坐": "坐", "臥": "卧", "睡": "睡", "眠": "眠", "望": "望",
    "看": "看", "視": "视", "觀": "观", "尋": "寻", "覓": "觅", "訪": "访",
    "問": "问", "答": "答", "應": "应", "許": "许", "諾": "诺", "辭": "辞",
    "別": "别", "離": "离", "送": "送", "迎": "迎", "逢": "逢", "遇": "遇",
    "相": "相", "共": "共", "同": "同", "似": "似", "猶": "犹", "若": "若",
    "如": "如", "當": "当", "應": "应", "須": "须", "將": "将", "欲": "欲",
    "願": "愿", "莫": "莫", "勿": "勿", "休": "休", "罷": "罢", "已": "已",
    "曾": "曾", "經": "经", "過": "过", "渡": "渡", "遊": "游", "從": "从",
    "隨": "随", "逐": "逐", "追": "追", "還": "还", "復": "复", "轉": "转",
    "繞": "绕", "環": "环", "圍": "围", "滿": "满", "空": "空", "虛": "虚",
    "實": "实", "真": "真", "假": "假", "善": "善", "惡": "恶", "美": "美",
    "醜": "丑", "好": "好", "壞": "坏", "難": "难", "易": "易", "險": "险",
    "安": "安", "寧": "宁", "定": "定", "亂": "乱", "治": "治", "興": "兴",
    "亡": "亡", "存": "存", "滅": "灭", "生": "生", "死": "死", "活": "活",
    "老": "老", "幼": "幼", "壯": "壮", "弱": "弱", "強": "强", "勝": "胜",
    "負": "负", "榮": "荣", "枯": "枯", "盛": "盛", "衰": "衰", "開": "开",
    "謝": "谢", "飄": "飘", "搖": "摇", "動": "动", "吹": "吹", "拂": "拂",
    "灑": "洒", "澆": "浇", "洗": "洗", "滌": "涤", "照": "照", "映": "映",
    "閃": "闪", "耀": "耀", "燦": "灿", "爛": "烂", "輝": "辉", "煌": "煌",
    "蕭": "萧", "條": "条", "淒": "凄", "涼": "凉", "寂": "寂", "寞": "寞",
    "孤": "孤", "獨": "独", "單": "单", "隻": "只", "鵝": "鹅", "鴨": "鸭",
    "雞": "鸡", "鵲": "鹊", "鴉": "鸦", "雁": "雁", "燕": "燕", "鷗": "鸥",
    "鷹": "鹰", "鶴": "鹤", "鳳": "凤", "凰": "凰", "鶯": "莺", "蝶": "蝶",
    "蜂": "蜂", "蟬": "蝉", "蟲": "虫", "蛙": "蛙", "蛇": "蛇", "龜": "龟",
    "龍": "龙", "虎": "虎", "獅": "狮", "象": "象", "鹿": "鹿", "猿": "猿",
    "猴": "猴", "犬": "犬", "狗": "狗", "貓": "猫", "鼠": "鼠", "牛": "牛",
    "羊": "羊", "豬": "猪", "漁": "渔", "樵": "樵", "耕": "耕", "織": "织",
    "蠶": "蚕", "絲": "丝", "線": "线", "針": "针", "繡": "绣", "錦": "锦",
    "羅": "罗", "紗": "纱", "綢": "绸", "緞": "缎", "布": "布", "帛": "帛",
    "紙": "纸", "筆": "笔", "墨": "墨", "硯": "砚", "書": "书", "卷": "卷",
    "冊": "册", "篇": "篇", "章": "章", "句": "句", "字": "字", "號": "号",
    "名": "名", "姓": "姓", "稱": "称", "讚": "赞", "頌": "颂", "詠": "咏",
    "題": "题", "記": "记", "傳": "传", "序": "序", "跋": "跋", "銘": "铭",
    "賦": "赋", "騷": "骚", "謠": "谣", "諺": "谚",
})

_WHISPER_MODEL = None


def _get_whisper_model():
    """Lazy-load cached faster-whisper-small on CPU INT8 (zero VRAM)."""
    global _WHISPER_MODEL
    if _WHISPER_MODEL is not None:
        return _WHISPER_MODEL
    from faster_whisper import WhisperModel
    try:
        _WHISPER_MODEL = WhisperModel(
            "small",
            device="cpu",
            compute_type="int8",
            local_files_only=True,
        )
    except Exception:
        _WHISPER_MODEL = WhisperModel(
            "small",
            device="cpu",
            compute_type="int8",
            local_files_only=False,
        )
    return _WHISPER_MODEL


def _norm_chars(text: str) -> str:
    """Keep only CJK/alphanumeric chars and normalize common traditional chars."""
    t = (text or "").translate(_T2S_MAP).lower()
    return "".join(re.findall(r"[\u4e00-\u9fa5a-z0-9]", t))


def _resample_24k_to_16k(audio_24k: np.ndarray, src_sr: int) -> np.ndarray:
    """Fast polyphase resampling to 16kHz float32 for faster-whisper."""
    arr = np.asarray(audio_24k, dtype=np.float32)
    if src_sr == 16000 or len(arr) == 0:
        return arr
    from scipy.signal import resample_poly
    import math
    g = math.gcd(16000, int(src_sr))
    return resample_poly(arr, 16000 // g, int(src_sr) // g).astype(np.float32)


def _dp_align(ref: str, hyp_chars: list[tuple[str, float, float]]) -> tuple[list[tuple[float, float] | None], float]:
    """
    Needleman-Wunsch monotonic global alignment between reference chars `ref`
    and ASR char stream `[(char, start, end), ...]`.
    Returns per-ref-char matched `(start, end)` or `None`, plus match ratio.
    """
    n = len(ref)
    m = len(hyp_chars)
    if n == 0 or m == 0:
        return [None] * n, 0.0

    # DP table: score and backtrace (0=diag, 1=up/skip ref, 2=left/skip hyp)
    dp = np.full((n + 1, m + 1), -10**9, dtype=np.int32)
    bt = np.zeros((n + 1, m + 1), dtype=np.int8)
    dp[0, 0] = 0
    for i in range(1, n + 1):
        dp[i, 0] = -i
        bt[i, 0] = 1
    for j in range(1, m + 1):
        dp[0, j] = -j
        bt[0, j] = 2

    hyp_s = [h[0] for h in hyp_chars]
    for i in range(1, n + 1):
        rc = ref[i - 1]
        for j in range(1, m + 1):
            sc_diag = dp[i - 1, j - 1] + (3 if rc == hyp_s[j - 1] else -1)
            sc_up = dp[i - 1, j] - 1
            sc_left = dp[i, j - 1] - 1
            if sc_diag >= sc_up and sc_diag >= sc_left:
                dp[i, j] = sc_diag
                bt[i, j] = 0
            elif sc_up >= sc_left:
                dp[i, j] = sc_up
                bt[i, j] = 1
            else:
                dp[i, j] = sc_left
                bt[i, j] = 2

    mapped: list[tuple[float, float] | None] = [None] * n
    i, j = n, m
    exact_hits = 0
    while i > 0 or j > 0:
        move = bt[i, j]
        if move == 0 and i > 0 and j > 0:
            _, s_t, e_t = hyp_chars[j - 1]
            mapped[i - 1] = (s_t, e_t)
            if ref[i - 1] == hyp_s[j - 1]:
                exact_hits += 1
            i -= 1
            j -= 1
        elif move == 1 and i > 0:
            i -= 1
        else:
            j -= 1

    return mapped, exact_hits / max(1, n)


def _snap_to_silence_valley(
    audio: np.ndarray,
    sr: int,
    approx_t: float,
    min_t: float,
    max_t: float,
    window_sec: float = 0.25,
) -> float:
    """Snap a boundary timestamp to the lowest-RMS 10ms energy valley near `approx_t`."""
    if len(audio) == 0 or max_t <= min_t:
        return approx_t
    frame_len = max(1, int(sr * 0.02))
    hop = max(1, int(sr * 0.01))
    lo_t = max(min_t, approx_t - window_sec)
    hi_t = min(max_t, approx_t + window_sec)
    if hi_t <= lo_t + 0.03:
        return max(min_t, min(max_t, approx_t))

    start_idx = max(0, int(lo_t * sr))
    end_idx = min(len(audio), int(hi_t * sr))
    seg = audio[start_idx:end_idx]
    if len(seg) < frame_len + hop:
        return max(min_t, min(max_t, approx_t))

    best_rms = float("inf")
    best_t = approx_t
    for pos in range(0, len(seg) - frame_len + 1, hop):
        chunk = seg[pos : pos + frame_len]
        rms = float(np.sqrt(np.mean(chunk * chunk)))
        t_mid = (start_idx + pos + frame_len * 0.5) / sr
        # Mild Gaussian bias toward approx_t so two equal silences prefer the closer one
        dist_penalty = 1.0 + 0.35 * abs(t_mid - approx_t) / max(0.05, window_sec)
        score = rms * dist_penalty
        if score < best_rms:
            best_rms = score
            best_t = t_mid

    return max(min_t, min(max_t, best_t))


def _proportional_fallback_bounds(
    audio: np.ndarray,
    sr: int,
    sub_texts: list[str],
    dur: float,
) -> list[float]:
    """Proportional CJK-length boundaries snapped to RMS silence valleys."""
    n_sub = len(sub_texts)
    weights = [max(1, len(_norm_chars(t))) for t in sub_texts]
    total_w = float(sum(weights))
    bounds: list[float] = [0.0]
    cum = 0.0
    for u_idx in range(n_sub - 1):
        cum += weights[u_idx]
        approx_t = dur * (cum / total_w)
        min_unit_d = max(0.22, 0.12 * weights[u_idx])
        rem_min = sum(max(0.22, 0.12 * weights[k]) for k in range(u_idx + 1, n_sub))
        lo = bounds[-1] + min_unit_d
        hi = dur - rem_min
        if hi <= lo:
            snapped = max(bounds[-1] + 0.08, min(dur - 0.08, approx_t))
        else:
            snapped = _snap_to_silence_valley(
                audio, sr, approx_t, lo, hi, window_sec=min(0.45, max(0.20, 0.25 * dur / n_sub))
            )
        bounds.append(snapped)
    bounds.append(dur)
    return bounds


def align_couplet_audio(
    audio_float: np.ndarray,
    sr: int,
    sub_texts: list[str],
) -> tuple[list[tuple[float, float]], float]:
    """
    Align a synthesized multi-sentence chunk (`couplet` or `block`) into
    `len(sub_texts)` monotonic `(start_sec, end_sec)` spans relative to `audio_float`.
    """
    n_sub = len(sub_texts)
    dur = len(audio_float) / float(sr) if sr > 0 else 0.0
    if n_sub == 0:
        return [], 1.0
    if n_sub == 1 or dur <= 0.05:
        return [(0.0, round(dur, 3))] * n_sub, 1.0

    ref_units = [_norm_chars(t) for t in sub_texts]
    ref_full = "".join(ref_units)
    if not ref_full:
        step = dur / n_sub
        return [(round(i * step, 3), round((i + 1) * step, 3)) for i in range(n_sub)], 0.5

    # Stage 1: Whisper CPU INT8 word-timestamp transcription
    hyp_chars: list[tuple[str, float, float]] = []
    try:
        model = _get_whisper_model()
        audio_16k = _resample_24k_to_16k(audio_float, sr)
        prompt = "普通话清晰朗读：" + "".join(sub_texts)
        segments, _ = model.transcribe(
            audio_16k,
            language="zh",
            word_timestamps=True,
            vad_filter=False,
            initial_prompt=prompt,
            condition_on_previous_text=False,
            beam_size=4,
        )
        for seg in segments:
            words = getattr(seg, "words", None) or []
            if words:
                for w in words:
                    chars = _norm_chars(getattr(w, "word", ""))
                    if not chars:
                        continue
                    ws = float(w.start)
                    we = max(ws + 0.02, float(w.end))
                    step = (we - ws) / len(chars)
                    for k, ch in enumerate(chars):
                        hyp_chars.append((ch, ws + k * step, ws + (k + 1) * step))
            else:
                chars = _norm_chars(getattr(seg, "text", ""))
                if chars:
                    ss = float(seg.start)
                    se = max(ss + 0.02, float(seg.end))
                    step = (se - ss) / len(chars)
                    for k, ch in enumerate(chars):
                        hyp_chars.append((ch, ss + k * step, ss + (k + 1) * step))
    except Exception:
        hyp_chars = []

    # Stage 2: Monotonic Needleman-Wunsch DP alignment
    if hyp_chars:
        mapped, hit_ratio = _dp_align(ref_full, hyp_chars)
    else:
        mapped, hit_ratio = [None] * len(ref_full), 0.0

    # Interpolate any unaligned reference characters linearly across known neighbors
    known = [(idx, val) for idx, val in enumerate(mapped) if val is not None]
    char_times: list[tuple[float, float]] = []
    if not known:
        step = dur / len(ref_full)
        char_times = [(i * step, (i + 1) * step) for i in range(len(ref_full))]
        confidence = 0.45
    else:
        char_times = [(0.0, 0.0)] * len(ref_full)
        for idx, val in known:
            char_times[idx] = val
        # Fill leading gap
        first_idx, (fs, _) = known[0]
        if first_idx > 0:
            step = fs / (first_idx + 1)
            for k in range(first_idx):
                char_times[k] = (k * step, (k + 1) * step)
        # Fill interior gaps
        for p in range(len(known) - 1):
            i1, (_, e1) = known[p]
            i2, (s2, _) = known[p + 1]
            if i2 - i1 > 1:
                span = max(0.02, s2 - e1)
                step = span / (i2 - i1 - 1)
                for k in range(i1 + 1, i2):
                    off = k - i1 - 1
                    char_times[k] = (e1 + off * step, e1 + (off + 1) * step)
        # Fill trailing gap
        last_idx, (_, le) = known[-1]
        if last_idx < len(ref_full) - 1:
            rem = max(0.02, dur - le)
            cnt = len(ref_full) - 1 - last_idx
            step = rem / cnt
            for k in range(last_idx + 1, len(ref_full)):
                off = k - last_idx - 1
                char_times[k] = (le + off * step, le + (off + 1) * step)
        confidence = max(0.5, min(1.0, 0.35 + 0.65 * hit_ratio))

    # Map char spans back to sub_texts
    raw_bounds: list[float] = [0.0]
    char_cursor = 0
    for u_idx in range(n_sub - 1):
        u_len = max(1, len(ref_units[u_idx]))
        end_c = min(len(char_times) - 1, char_cursor + u_len - 1)
        next_c = min(len(char_times) - 1, char_cursor + u_len)
        mid_t = 0.5 * (char_times[end_c][1] + char_times[next_c][0])
        raw_bounds.append(mid_t)
        char_cursor += u_len
    raw_bounds.append(dur)

    # Sanity check against collapsed, wildly stretched, or rate-inverted unit durations
    sane = (hit_ratio >= 0.30 and len(known) >= max(2, len(ref_full) // 4))
    if sane:
        avg_sec_per_char = dur / max(1, len(ref_full))
        for k in range(n_sub):
            cjk_k = max(1, len(ref_units[k]))
            seg_d = raw_bounds[k + 1] - raw_bounds[k]
            min_d = max(0.18, 0.085 * cjk_k)
            unit_sec_per_char = seg_d / cjk_k
            # Reject extreme mismatches (e.g. duplicated phrases shifting all matches to 1 unit)
            if seg_d < min_d or (cjk_k >= 4 and (unit_sec_per_char < avg_sec_per_char * 0.38 or unit_sec_per_char > avg_sec_per_char * 2.4)):
                sane = False
                break

    if not sane:
        snapped_bounds = _proportional_fallback_bounds(audio_float, sr, sub_texts, dur)
        confidence = min(confidence, 0.62)
    else:
        # Stage 3: Snap internal split points to RMS silence valleys while respecting minimum unit duration
        snapped_bounds = [0.0]
        for b_idx in range(1, n_sub):
            cjk_prev = max(1, len(ref_units[b_idx - 1]))
            cjk_next = max(1, len(ref_units[b_idx]))
            prev_b = snapped_bounds[-1] + max(0.16, 0.08 * cjk_prev)
            next_limit = raw_bounds[b_idx + 1] - max(0.16, 0.08 * cjk_next)
            if next_limit <= prev_b:
                snapped = max(snapped_bounds[-1] + 0.10, min(dur - 0.10, raw_bounds[b_idx]))
            else:
                snapped = _snap_to_silence_valley(audio_float, sr, raw_bounds[b_idx], prev_b, next_limit)
            snapped_bounds.append(snapped)
        snapped_bounds.append(dur)

    spans: list[tuple[float, float]] = []
    frame_len = max(1, int(sr * 0.01))
    hop = max(1, int(sr * 0.005))
    peak_global = float(np.max(np.abs(audio_float))) if len(audio_float) > 0 else 0.0
    speech_thresh = max(0.001, peak_global * (10.0 ** (-44.0 / 20.0)))

    for k in range(n_sub):
        s_t = round(snapped_bounds[k], 3)
        e_t = round(max(s_t + 0.05, snapped_bounds[k + 1]), 3)
        if k == n_sub - 1:
            e_t = round(dur, 3)

        # Tighten span edges gently to active speech (+0.055s lead, +0.065s tail) so single-sentence
        # clicks avoid dead air while preserving initial soft consonants.
        idx_s = max(0, int(s_t * sr))
        idx_e = min(len(audio_float), int(e_t * sr))
        seg = audio_float[idx_s:idx_e]
        if len(seg) > frame_len * 4 and peak_global > 1e-4:
            active_pos = [
                p for p in range(0, len(seg) - frame_len + 1, hop)
                if float(np.sqrt(np.mean(seg[p : p + frame_len] ** 2))) >= speech_thresh
            ]
            if active_pos:
                tight_s = s_t + max(0.0, active_pos[0] / float(sr) - 0.055)
                tight_e = s_t + min(len(seg) / float(sr), (active_pos[-1] + frame_len) / float(sr) + 0.065)
                if tight_e - tight_s >= 0.14:
                    s_t = round(tight_s, 3)
                    e_t = round(tight_e, 3)

        spans.append((s_t, e_t))

    return spans, round(confidence, 3)
