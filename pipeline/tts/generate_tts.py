# -*- coding: utf-8 -*-
"""
pipeline/tts/generate_tts.py
Local RTX 4060 (BF16) speech synthesis pipeline for StarRead using Qwen3-TTS-12Hz-1.7B-CustomVoice.

Supports:
- Automatic engine selection: `faster-qwen3-tts` (CUDA Graphs) with seamless fallback to `qwen-tts` (SDPA)
- Smart hybrid synthesis: exact mathematical sentence concatenation + CPU faster-whisper couplet alignment
- Resumable per-volume / per-id / limited batch execution
- PyAV `libmp3lame` 48kbps mono MP3 encoding (configurable via `--bitrate`, no external ffmpeg binary required)

Usage:
  py -3.12 pipeline/tts/generate_tts.py --dry-run --volume 1a
  py -3.12 pipeline/tts/generate_tts.py --id poem-35 school-15 pep-g4-030
  py -3.12 pipeline/tts/generate_tts.py --volume 1a
  py -3.12 pipeline/tts/generate_tts.py --volume all
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    from pipeline.tts import _env  # noqa: F401
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
    from pipeline.tts import _env  # noqa: F401
import numpy as np
from pipeline.common import SLUG_TO_VOLUME, load_corpus
from pipeline.tts._env import (
    ANCHORS_DIR,
    AUDIO_OUT_DIR,
    DEFAULT_MODEL_DIR,
    META_DIR,
    VOICE_PLAN_PATH,
)
from pipeline.tts.aligner import align_couplet_audio
from pipeline.tts.build_manifest import (
    _write_manifest_file,
    atomic_write_text,
    build_manifest,
    compute_manifest_entries,
)

DEFAULT_BITRATE = 48000
DEFAULT_MAX_SEQ_LEN = 1280


ANCHOR_SPECS: dict[str, dict] = {
    "Vivian": {
        "speaker": "Vivian",
        "filename": "vivian_chan_v1.pt",
        "ref_text": "四年黑暗中的苦工，一个月阳光下的享乐，这就是蝉的生活。",
        "instruct": (
            "以明晰亲和、自然流畅且充满求知感的科普讲述语气朗读，"
            "重难点概念处讲得清楚易懂，语调含笑、充满生机与朝气；"
            "语速自然从容、流畅连贯、情感真挚，富有文学朗诵质感。"
        ),
        "seed": 42,
        "temperature": 0.78,
    },
    "Vivian_Poem": {
        "speaker": "Vivian",
        "filename": "vivian_poem_v1.pt",
        "ref_text": "明月松间照，清泉石上流。飞流直下三千尺，疑是银河落九天。",
        "instruct": (
            "以明晰亲和、富有诗意节奏感的古诗朗读语气读出，"
            "按五言二三、七言二二三的节拍轻重有致、朗朗上口，"
            "韵脚清晰自然，语速从容平稳。"
        ),
        "seed": 42,
        "candidate_seeds": (42, 7, 17, 99, 143),
        "target_cps_range": (1.58, 1.85),
        "target_cps": 1.70,
        "temperature": 0.72,
        "max_new_tokens": 360,
        "trail_sil_sec": 0.45,
    },
    "Uncle_Fu": {
        "speaker": "Uncle_Fu",
        "filename": "uncle_fu_doc_v1.pt",
        "ref_text": "岁月如流，山川静默，古人在字里行间留下的沉思，至今依然清晰可闻。",
        "instruct": (
            "以沉静温润、从容稳重的纪录片男旁白声音朗读，"
            "音色平和端正，语速略缓有分寸，每个句尾自然下沉降调收住。"
        ),
        "seed": 42,
        "temperature": 0.72,
    },
}


class TTSEngine:
    """Wrapper unifying FasterQwen3TTS (CUDA Graphs) and Qwen3TTSModel (SDPA)."""

    def __init__(self, engine_mode: str, model_dir: Path, max_seq_len: int = DEFAULT_MAX_SEQ_LEN):
        self.requested_mode = engine_mode
        self.model_dir = model_dir
        self.max_seq_len = max_seq_len
        self.backend_name = ""
        self.model = None
        self.torch = None
        self._anchors: dict[str, dict] = {}
        self._anchor_gpu_cache: dict[str, dict] = {}
        self._instruct_ids_cache: dict[str, list] = {}
        self._suppress_mask_cache: dict[tuple[int, int, str], tuple[object, object]] = {}
        self._packed_pred_embed: tuple[object, object] | None = None
        self._packed_pred_embed_checked: bool = False
        self._arange_cache: object | None = None
        self._load_model()

    def _load_model(self) -> None:
        import torch
        self.torch = torch

        if not torch.cuda.is_available():
            raise RuntimeError(
                "未检测到可用 CUDA GPU。请确认 RTX 4060 混合模式放行与 PyTorch CUDA 安装。"
            )

        gpu_name = torch.cuda.get_device_name(0)
        print(f"[GPU] 检测到显卡: {gpu_name} | PyTorch {torch.__version__}", flush=True)

        if not self.model_dir.exists():
            raise FileNotFoundError(
                f"未找到本地模型目录: {self.model_dir}\n"
                "请先通过 ModelScope 下载 Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice。"
            )

        if self.requested_mode in ("auto", "faster"):
            try:
                from faster_qwen3_tts import FasterQwen3TTS
                print(f"[LOAD] 正在加载 FasterQwen3TTS (CUDA Graphs, bfloat16): {self.model_dir}", flush=True)
                t0 = time.perf_counter()
                self.model = FasterQwen3TTS.from_pretrained(
                    str(self.model_dir),
                    device="cuda",
                    dtype=torch.bfloat16,
                    attn_implementation="sdpa",
                    max_seq_len=self.max_seq_len,
                    local_files_only=True,
                )
                # Balance predictor stability (consistent timbre/pitch) with natural speech rhythm
                if hasattr(self.model, "predictor_graph") and self.model.predictor_graph is not None:
                    self.model.predictor_graph.do_sample = True
                    self.model.predictor_graph.temperature = 0.65
                    self.model.predictor_graph.top_k = 30
                    self.model.predictor_graph.top_p = 0.90
                self.backend_name = "faster-qwen3-tts"
                print(f"[LOAD] FasterQwen3TTS 加载完成 ({time.perf_counter() - t0:.1f}s) | "
                      f"已占显存 {torch.cuda.memory_allocated() / 1024 / 1024:.0f} MB", flush=True)
                return
            except Exception as exc:
                if self.requested_mode == "faster":
                    raise
                print(f"[WARN] FasterQwen3TTS 加载失败 ({exc})，自动回退至 qwen-tts SDPA...", flush=True)

        self._load_sdpa_fallback()

    def _load_sdpa_fallback(self) -> None:
        torch = self.torch
        from qwen_tts import Qwen3TTSModel
        print(f"[LOAD] 正在加载 Qwen3TTSModel (SDPA, bfloat16): {self.model_dir}", flush=True)
        t0 = time.perf_counter()
        try:
            self.model = Qwen3TTSModel.from_pretrained(
                str(self.model_dir),
                device_map="cuda:0",
                dtype=torch.bfloat16,
                attn_implementation="sdpa",
            )
        except TypeError:
            self.model = Qwen3TTSModel.from_pretrained(
                str(self.model_dir),
                device_map="cuda:0",
                torch_dtype=torch.bfloat16,
                attn_implementation="sdpa",
            )
        self.backend_name = "qwen-tts-sdpa"
        print(f"[LOAD] Qwen3TTSModel (SDPA) 加载完成 ({time.perf_counter() - t0:.1f}s) | "
              f"已占显存 {torch.cuda.memory_allocated() / 1024 / 1024:.0f} MB", flush=True)

    def get_or_create_anchor(self, anchor_key: str) -> dict:
        """Load or deterministically synthesize an acoustic ICL anchor for `anchor_key`."""
        if anchor_key in self._anchors:
            return self._anchors[anchor_key]

        spec = ANCHOR_SPECS[anchor_key]
        base_speaker = spec.get("speaker", anchor_key)
        ANCHORS_DIR.mkdir(parents=True, exist_ok=True)
        anchor_path = ANCHORS_DIR / spec["filename"]
        torch = self.torch

        if anchor_path.exists():
            data = torch.load(str(anchor_path), map_location="cpu", weights_only=True)
            self._anchors[anchor_key] = data
            return data

        from faster_qwen3_tts.generate import fast_generate

        print(f"[ANCHOR] 正在生成 {anchor_key} ({base_speaker}) 基准声学锚点: {anchor_path.name}", flush=True)
        candidate_seeds = spec.get("candidate_seeds", (spec["seed"],))
        target_cps_range = spec.get("target_cps_range")
        cjk_n = max(1, len(re.findall(r"[\u4e00-\u9fa5]", spec["ref_text"])))

        best_cand: tuple[float, float, np.ndarray, int, object, int] | None = None
        for cand_seed in candidate_seeds:
            torch.manual_seed(cand_seed)
            torch.cuda.manual_seed_all(cand_seed)

            bm, talker, config, tie, tam, tth, tpe = self.model._prepare_generation_custom(
                text=spec["ref_text"],
                language="Chinese",
                speaker=base_speaker,
                instruct=spec["instruct"],
                non_streaming_mode=True,
            )
            codes, _ = fast_generate(
                talker=talker,
                talker_input_embeds=tie,
                attention_mask=tam,
                trailing_text_hiddens=tth,
                tts_pad_embed=tpe,
                config=config,
                predictor_graph=self.model.predictor_graph,
                talker_graph=self.model.talker_graph,
                max_new_tokens=int(spec.get("max_new_tokens", 320)),
                min_new_tokens=20 if target_cps_range else 15,
                temperature=spec["temperature"],
                top_k=35,
                top_p=0.90,
                do_sample=True,
                repetition_penalty=1.06,
            )
            if codes is None:
                continue

            rw_list, sr = bm.speech_tokenizer.decode({"audio_codes": codes.unsqueeze(0)})
            raw_item = rw_list[0]
            if hasattr(raw_item, "detach"):
                raw_item = raw_item.detach().cpu().float().numpy()
            rw = trim_silence_and_fade(np.asarray(raw_item, dtype=np.float32).reshape(-1), int(sr))
            cps = cjk_n / max(0.01, len(rw) / float(sr))
            dist = abs(cps - float(spec.get("target_cps", cps)))
            if best_cand is None or dist < best_cand[0]:
                best_cand = (dist, cps, rw, int(sr), bm, cand_seed)
            if target_cps_range and target_cps_range[0] <= cps <= target_cps_range[1]:
                break

        if best_cand is None:
            raise RuntimeError(f"生成声学锚点失败 ({anchor_key})")

        _, best_cps, rw, sr, bm, chosen_seed = best_cand
        trail_sil_sec = float(spec.get("trail_sil_sec", 0.40))
        rw_sil = np.concatenate([rw, np.zeros(int(trail_sil_sec * sr), dtype=np.float32)])
        ref_codes_sil = bm.speech_tokenizer.encode(rw_sil, sr=sr).audio_codes[0].detach().cpu()

        spk_id = bm.config.talker_config.spk_id[base_speaker.lower()]
        spk_emb = bm.talker.get_input_embeddings()(
            torch.tensor(spk_id, device=bm.talker.device, dtype=torch.long)
        ).detach().cpu()

        anchor_data = {
            "ref_text": spec["ref_text"],
            "ref_codes": ref_codes_sil,
            "spk_emb": spk_emb,
            "sr": int(sr),
            "cps": round(best_cps, 3),
        }
        tmp_path = anchor_path.with_name(anchor_path.stem + ".tmp.pt")
        torch.save(anchor_data, str(tmp_path))
        os.replace(tmp_path, anchor_path)
        self._anchors[anchor_key] = anchor_data
        print(
            f"[ANCHOR] 已保存 {anchor_key} 锚点 (seed={chosen_seed}, {ref_codes_sil.shape[0]/12.0:.2f}s, "
            f"{best_cps:.2f} ch/s) -> {anchor_path.name}",
            flush=True,
        )
        return anchor_data

    def _get_suppress_masks(self, vocab_size: int, eos_id: int, device) -> tuple[object, object]:
        key = (vocab_size, eos_id, str(device))
        cached = self._suppress_mask_cache.get(key)
        if cached is not None:
            return cached
        torch = self.torch
        mask = torch.zeros(vocab_size, dtype=torch.bool, device=device)
        suppress_start = max(0, vocab_size - 1024)
        mask[suppress_start:] = True
        if 0 <= eos_id < vocab_size:
            mask[eos_id] = False
        mask_eos = mask.clone()
        if 0 <= eos_id < vocab_size:
            mask_eos[eos_id] = True
        self._suppress_mask_cache[key] = (mask, mask_eos)
        return mask, mask_eos

    def _get_packed_predictor_embeds(self, predictor, num_code_groups: int, device):
        if self._packed_pred_embed_checked:
            return self._packed_pred_embed
        self._packed_pred_embed_checked = True
        torch = self.torch
        try:
            embeds = predictor.get_input_embeddings()
            expected_n = num_code_groups - 1
            if len(embeds) != expected_n or expected_n == 0:
                return None
            first = embeds[0]
            if not isinstance(first, torch.nn.Embedding):
                return None
            vocab_n = first.num_embeddings
            dim_h = first.embedding_dim
            if not all(
                isinstance(e, torch.nn.Embedding)
                and e.num_embeddings == vocab_n
                and e.embedding_dim == dim_h
                and e.weight.device == device
                for e in embeds
            ):
                return None
            packed_weight = torch.cat([e.weight.detach() for e in embeds], dim=0).contiguous()
            offsets = torch.arange(expected_n, device=device, dtype=torch.long) * vocab_n
            self._packed_pred_embed = (packed_weight, offsets)
            return self._packed_pred_embed
        except Exception:
            self._packed_pred_embed = None
            return None

    def _get_anchor_gpu(self, anchor_key: str) -> dict:
        cached = self._anchor_gpu_cache.get(anchor_key)
        if cached is not None:
            return cached
        anchor = self.get_or_create_anchor(anchor_key)
        bm = self.model.model.model
        dev = bm.talker.device
        ref_codes_dev = anchor["ref_codes"].to(dev)
        spk_emb_dev = anchor["spk_emb"].to(dev)
        ref_ids = [self.model.model._tokenize_texts([self.model.model._build_ref_text(anchor["ref_text"])])[0]]
        vcp = {
            "ref_code": [ref_codes_dev],
            "ref_spk_embedding": [spk_emb_dev],
            "x_vector_only_mode": [False],
            "icl_mode": [True],
        }
        entry = {
            "sr": int(anchor["sr"]),
            "ref_codes_dev": ref_codes_dev,
            "ref_ids": ref_ids,
            "vcp": vcp,
        }
        self._anchor_gpu_cache[anchor_key] = entry
        return entry

    def _get_instruct_ids(self, instruct: str) -> list:
        if not instruct:
            return [None]
        cached = self._instruct_ids_cache.get(instruct)
        if cached is not None:
            return cached
        val = [self.model.model._tokenize_texts([self.model.model._build_instruct_text(instruct)])[0]]
        self._instruct_ids_cache[instruct] = val
        return val

    def _fast_generate_exact(
        self,
        talker,
        talker_input_embeds,
        attention_mask,
        trailing_text_hiddens,
        tts_pad_embed,
        config,
        predictor_graph,
        talker_graph,
        max_new_tokens: int,
        min_new_tokens: int = 3,
        temperature: float = 0.75,
        top_k: int = 35,
        top_p: float = 0.90,
        do_sample: bool = True,
        repetition_penalty: float = 1.06,
    ):
        """Bit-exact equivalent of faster_qwen3_tts.generate.fast_generate with zero-sync overhead."""
        torch = self.torch
        import torch.nn.functional as F
        from faster_qwen3_tts.sampling import sample_logits

        eos_id = config.codec_eos_token_id
        num_code_groups = config.num_code_groups
        vocab_size = config.vocab_size
        device = talker_input_embeds.device

        suppress_mask, suppress_mask_with_eos = self._get_suppress_masks(vocab_size, eos_id, device)
        predictor = talker.code_predictor
        talker_codec_embed = talker.get_input_embeddings()
        talker_codec_head = talker.codec_head
        packed_pred = self._get_packed_predictor_embeds(predictor, num_code_groups, device)
        predictor_codec_embeds = None if packed_pred is not None else predictor.get_input_embeddings()

        out = talker.forward(
            inputs_embeds=talker_input_embeds,
            attention_mask=attention_mask,
            use_cache=True,
            output_hidden_states=True,
            return_dict=True,
            trailing_text_hidden=trailing_text_hiddens,
            tts_pad_embed=tts_pad_embed,
            generation_step=None,
            past_hidden=None,
            past_key_values=None,
        )

        talker_past_kv = out.past_key_values
        past_hidden = out.past_hidden
        gen_step = out.generation_step

        logits = out.logits[:, -1, :]
        token = sample_logits(
            logits,
            temperature=temperature,
            top_k=top_k,
            top_p=top_p,
            do_sample=do_sample,
            suppress_mask=suppress_mask_with_eos if min_new_tokens > 0 else suppress_mask,
            suppress_tokens=None,
        )

        if (
            hasattr(talker_graph, "static_cache")
            and hasattr(talker_graph, "num_layers")
            and hasattr(talker_past_kv, "layers")
        ):
            talker_graph.static_cache.reset()
            prefill_len = 0
            if talker_graph.num_layers > 0:
                seq_len = talker_past_kv.layers[0].keys.shape[2]
                if seq_len > talker_graph.max_seq_len:
                    raise RuntimeError(
                        f"Input is too long: prefill has {seq_len} tokens but max_seq_len={talker_graph.max_seq_len}. "
                        "Use shorter text or shorter reference audio."
                    )
                if self._arange_cache is None or self._arange_cache.device != device or self._arange_cache.numel() < seq_len:
                    self._arange_cache = torch.arange(max(talker_graph.max_seq_len, seq_len), device=device)
                cache_pos = self._arange_cache[:seq_len]
                for li in range(talker_graph.num_layers):
                    layer = talker_past_kv.layers[li]
                    talker_graph.static_cache.update(layer.keys, layer.values, li, {"cache_position": cache_pos})
                prefill_len = seq_len
        else:
            prefill_len = talker_graph.prefill_kv(talker_past_kv)

        rope_deltas = getattr(talker, "rope_deltas", None)
        talker_graph.set_generation_state(attention_mask, rope_deltas)

        all_codec_buf = torch.empty((max_new_tokens, num_code_groups), dtype=torch.long, device=device)
        seen_tokens = torch.zeros(vocab_size, dtype=torch.bool, device=device) if repetition_penalty != 1.0 else None
        n_steps = 0
        trailing_len = trailing_text_hiddens.shape[1]

        for step_idx in range(max_new_tokens):
            if token.item() == eos_id:
                break

            last_id_hidden = talker_codec_embed(token.unsqueeze(1))
            pred_input = torch.cat((past_hidden, last_id_hidden), dim=1)
            codebook_token_ids = predictor_graph.run(pred_input)

            all_codec_buf[step_idx, 0] = token.squeeze()
            all_codec_buf[step_idx, 1:] = codebook_token_ids
            n_steps = step_idx + 1
            if seen_tokens is not None:
                seen_tokens[token.squeeze()] = True

            if packed_pred is not None:
                packed_weight, offsets = packed_pred
                pred_embeds = F.embedding(codebook_token_ids + offsets, packed_weight).unsqueeze(0)
                inputs_embeds = torch.cat([last_id_hidden, pred_embeds], dim=1).sum(1, keepdim=True)
            else:
                codec_hiddens = [last_id_hidden]
                for i in range(num_code_groups - 1):
                    codec_hiddens.append(predictor_codec_embeds[i](codebook_token_ids[i].unsqueeze(0).unsqueeze(0)))
                inputs_embeds = torch.cat(codec_hiddens, dim=1).sum(1, keepdim=True)

            if gen_step < trailing_len:
                inputs_embeds = inputs_embeds + trailing_text_hiddens[:, gen_step].unsqueeze(1)
            else:
                inputs_embeds = inputs_embeds + tts_pad_embed

            current_pos = prefill_len + step_idx
            if current_pos >= talker_graph.max_seq_len - 1:
                break

            hidden_states = talker_graph.run(inputs_embeds, position=current_pos)
            logits = talker_codec_head(hidden_states[:, -1, :]).unsqueeze(0)

            if seen_tokens is not None:
                penalized = torch.where(
                    logits > 0,
                    logits / repetition_penalty,
                    logits * repetition_penalty,
                )
                logits = torch.where(seen_tokens, penalized, logits)

            suppress_eos = n_steps < min_new_tokens
            token = sample_logits(
                logits.squeeze(0),
                temperature=temperature,
                top_k=top_k,
                top_p=top_p,
                do_sample=do_sample,
                suppress_mask=suppress_mask_with_eos if suppress_eos else suppress_mask,
                suppress_tokens=None,
            )
            past_hidden = hidden_states[:, -1:, :].clone()
            gen_step += 1

        if n_steps > 0:
            return all_codec_buf[:n_steps]
        return None

    def synthesize(
        self,
        text: str,
        speaker: str,
        instruct: str,
        max_new_tokens: int,
        temperature: float = 0.75,
        top_k: int = 35,
        top_p: float = 0.90,
        repetition_penalty: float = 1.06,
        seed: int = 42,
        anchor_key: str | None = None,
    ) -> tuple[np.ndarray, int]:
        torch = self.torch
        eff_anchor = anchor_key or speaker
        try:
            if self.backend_name == "faster-qwen3-tts" and eff_anchor in ANCHOR_SPECS:
                anchor_gpu = self._get_anchor_gpu(eff_anchor)
                if seed is not None:
                    torch.manual_seed(seed)
                    torch.cuda.manual_seed_all(seed)
                bm = self.model.model.model
                ref_codes_dev = anchor_gpu["ref_codes_dev"]

                input_ids = self.model.model._tokenize_texts([self.model.model._build_assistant_text(text)])
                ref_ids = anchor_gpu["ref_ids"]
                instruct_ids = self._get_instruct_ids(instruct)
                vcp = anchor_gpu["vcp"]
                with torch.inference_mode():
                    tie, tam, tth, tpe = self.model._build_talker_inputs_local(
                        m=bm,
                        input_ids=input_ids,
                        ref_ids=ref_ids,
                        voice_clone_prompt=vcp,
                        languages=["Chinese"],
                        speakers=None,
                        non_streaming_mode=True,
                        instruct_ids=instruct_ids,
                    )
                    if not self.model._warmed_up:
                        self.model.warmup(tie.shape[1])
                    bm.talker.rope_deltas = None
                    out_codes = self._fast_generate_exact(
                        talker=bm.talker,
                        talker_input_embeds=tie,
                        attention_mask=tam,
                        trailing_text_hiddens=tth,
                        tts_pad_embed=tpe,
                        config=bm.config.talker_config,
                        predictor_graph=self.model.predictor_graph,
                        talker_graph=self.model.talker_graph,
                        max_new_tokens=max_new_tokens,
                        min_new_tokens=3,
                        temperature=temperature,
                        top_k=top_k,
                        top_p=top_p,
                        do_sample=True,
                        repetition_penalty=repetition_penalty,
                    )
                    if out_codes is None:
                        sr = anchor_gpu["sr"]
                        return np.zeros(int(sr * 0.2), dtype=np.float32), sr

                    comb = torch.cat([ref_codes_dev, out_codes], dim=0)
                    a_list, sr = bm.speech_tokenizer.decode({"audio_codes": comb.unsqueeze(0)})
                    raw_item = a_list[0]
                    if hasattr(raw_item, "detach"):
                        raw_item = raw_item.detach().cpu().float().numpy()
                    a_full = np.asarray(raw_item, dtype=np.float32).reshape(-1)
                    cut = int(ref_codes_dev.shape[0] / comb.shape[0] * len(a_full))
                    return a_full[cut:].copy(), int(sr)

            if seed is not None:
                torch.manual_seed(seed)
                torch.cuda.manual_seed_all(seed)
            with torch.inference_mode():
                wavs, sr = self.model.generate_custom_voice(
                    text=text,
                    language="Chinese",
                    speaker=speaker,
                    instruct=instruct,
                    non_streaming_mode=True,
                    max_new_tokens=max_new_tokens,
                    temperature=temperature,
                    top_k=top_k,
                    top_p=top_p,
                    repetition_penalty=repetition_penalty,
                )
        except Exception as exc:
            if self.backend_name == "faster-qwen3-tts" and self.requested_mode == "auto":
                print(f"\n[WARN] FasterQwen3TTS 运行时异常 ({exc})，平滑切换至 qwen-tts SDPA...", flush=True)
                del self.model
                self.model = None
                gc.collect()
                torch.cuda.empty_cache()
                self._load_sdpa_fallback()
                return self.synthesize(
                    text=text,
                    speaker=speaker,
                    instruct=instruct,
                    max_new_tokens=max_new_tokens,
                    temperature=temperature,
                    top_k=top_k,
                    top_p=top_p,
                    repetition_penalty=repetition_penalty,
                    seed=seed,
                    anchor_key=anchor_key,
                )
            raise

        wav = wavs[0]
        if hasattr(wav, "detach"):
            wav = wav.detach().cpu().float().numpy()
        wav = np.asarray(wav, dtype=np.float32).reshape(-1)
        return wav, int(sr)


def trim_silence_and_fade(
    wav: np.ndarray,
    sr: int,
    lead_keep_sec: float = 0.055,
    tail_keep_sec: float = 0.060,
    lead_thresh_db: float = -48.0,
    tail_thresh_db: float = -38.0,
    thresh_db: float | None = None,
) -> np.ndarray:
    """Trim excessive leading/trailing silence while preserving initial unvoiced consonants and onset breath."""
    if len(wav) == 0 or sr <= 0:
        return wav
    peak = float(np.max(np.abs(wav)))
    if peak < 1e-4:
        return wav

    if thresh_db is not None:
        lead_thresh_db = thresh_db
        tail_thresh_db = thresh_db

    frame_len = max(1, int(sr * 0.01))
    hop = max(1, int(sr * 0.005))
    if len(wav) >= frame_len:
        windows = np.lib.stride_tricks.sliding_window_view(wav, frame_len)[::hop]
        rms_arr = np.sqrt(np.mean(windows * windows, axis=1, dtype=np.float32))
        pos_arr = np.arange(0, len(wav) - frame_len + 1, hop)
    else:
        rms_arr = np.array([float(np.sqrt(np.mean(wav * wav)))], dtype=np.float32)
        pos_arr = np.array([0], dtype=np.int64)

    if len(rms_arr) == 0:
        return wav

    max_rms = float(np.max(rms_arr))
    lead_thresh = max(0.0008, max_rms * (10.0 ** (lead_thresh_db / 20.0)))
    tail_thresh = max(0.0015, max_rms * (10.0 ** (tail_thresh_db / 20.0)))
    active_lead = np.flatnonzero(rms_arr >= lead_thresh)
    active_tail = np.flatnonzero(rms_arr >= tail_thresh)
    if len(active_lead) == 0 or len(active_tail) == 0:
        return wav

    s_idx = max(0, int(pos_arr[active_lead[0]]) - int(lead_keep_sec * sr))
    e_idx = min(len(wav), int(pos_arr[active_tail[-1]]) + frame_len + int(tail_keep_sec * sr))
    if e_idx <= s_idx:
        s_idx = max(0, int(pos_arr[active_lead[0]]) - int(lead_keep_sec * sr))
        e_idx = min(len(wav), int(pos_arr[active_lead[-1]]) + frame_len + int(tail_keep_sec * sr))
    trimmed = wav[s_idx:e_idx].copy()

    # Apply gentle 4ms fade-in/out so soft initial consonants stay intact without splice clicks
    fade_n = min(int(sr * 0.004), len(trimmed) // 4)
    if fade_n > 1:
        ramp = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
        trimmed[:fade_n] *= ramp
        trimmed[-fade_n:] *= ramp[::-1]

    return trimmed


def normalize_segment_rms(wav: np.ndarray, sr: int, target_db: float = -19.0) -> np.ndarray:
    """Normalize segment active speech RMS toward `target_db` with smooth soft-knee limiting."""
    if len(wav) == 0 or sr <= 0:
        return wav
    frame_len = max(1, int(sr * 0.01))
    hop = max(1, int(sr * 0.01))
    if len(wav) >= frame_len:
        windows = np.lib.stride_tricks.sliding_window_view(wav, frame_len)[::hop]
        rms_arr = np.sqrt(np.mean(windows * windows, axis=1, dtype=np.float32))
    else:
        rms_arr = np.array([float(np.sqrt(np.mean(wav * wav)))], dtype=np.float32)
    if len(rms_arr) == 0:
        return wav

    max_rms = float(np.max(rms_arr))
    gate = max(0.002, max_rms * (10.0 ** (-30.0 / 20.0)))
    active = rms_arr[rms_arr >= gate]
    if len(active) == 0:
        return wav

    active_rms = float(np.sqrt(np.mean(np.square(active))))
    if active_rms < 1e-4:
        return wav

    target_rms = 10.0 ** (target_db / 20.0)
    gain = float(np.clip(target_rms / active_rms, 0.35, 4.0))
    scaled = wav * gain

    knee = 0.84
    headroom = 0.08
    abs_x = np.abs(scaled)
    over = np.maximum(0.0, abs_x - knee)
    limited = np.where(
        abs_x > knee,
        np.sign(scaled) * (knee + headroom * np.tanh(over / headroom)),
        scaled,
    )
    return np.clip(limited, -0.96, 0.96).astype(np.float32)


def peak_normalize(wav: np.ndarray, target_peak: float = 0.88) -> np.ndarray:
    """Gently normalize article peak amplitude without clipping."""
    if len(wav) == 0:
        return wav
    peak = float(np.max(np.abs(wav)))
    if peak < 1e-4:
        return wav
    gain = min(4.0, target_peak / peak)
    return np.clip(wav * gain, -0.99, 0.99).astype(np.float32)


def encode_mp3_pyav(
    wav_float: np.ndarray,
    sr: int,
    out_path: Path,
    bitrate: int = DEFAULT_BITRATE,
) -> None:
    """Encode 24kHz mono float32 waveform to mono MP3 using PyAV (no external ffmpeg)."""
    import av

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.stem + ".tmp.mp3")
    if tmp_path.exists():
        tmp_path.unlink()

    pcm_i16 = np.clip(wav_float * 32767.0, -32768.0, 32767.0).astype(np.int16)
    chunk_samples = sr  # encode in 1-second frames for predictable buffering

    try:
        container = av.open(str(tmp_path), mode="w", format="mp3")
        stream = container.add_stream("libmp3lame", rate=sr, layout="mono")
        stream.bit_rate = bitrate
        resampler = av.AudioResampler(
            format=stream.format.name,
            layout="mono",
            rate=sr,
        )

        pts = 0
        for start in range(0, len(pcm_i16), chunk_samples):
            chunk = pcm_i16[start : start + chunk_samples].reshape(1, -1)
            frame = av.AudioFrame.from_ndarray(chunk, format="s16", layout="mono")
            frame.sample_rate = sr
            frame.pts = pts
            pts += chunk.shape[1]

            for rframe in resampler.resample(frame):
                for packet in stream.encode(rframe):
                    container.mux(packet)

        for rframe in resampler.resample(None):
            for packet in stream.encode(rframe):
                container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)

        container.close()
        os.replace(tmp_path, out_path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def synthesize_article(
    engine: TTSEngine,
    entry: dict,
    pause_scale: float = 1.0,
    bitrate: int = DEFAULT_BITRATE,
) -> dict:
    """Synthesize all groups of one article, align any poem couplets, and export MP3 + meta."""
    sid = entry["id"]
    speaker = entry["speaker"]
    instruct = entry["instruct"]
    units = entry["units"]
    groups = entry["synth_groups"]

    if engine.torch is not None:
        engine.torch.cuda.reset_peak_memory_stats()

    t_start = time.perf_counter()
    sr_ref = 24000
    segments_pcm: list[np.ndarray] = []
    unit_timestamps: list[list[float] | None] = [None] * len(units)
    couplet_confidences: list[float] = []
    cursor_sec = 0.0

    base_temp = 0.72 if speaker == "Uncle_Fu" else 0.75
    trim_kw = {
        "lead_keep_sec": 0.055,
        "tail_keep_sec": 0.060,
        "lead_thresh_db": -48.0,
        "tail_thresh_db": -38.0,
    }

    for g_idx, g in enumerate(groups):
        anchor_key = g.get("anchor_key") or speaker
        g_instruct = g.get("instruct") or instruct
        is_poem_verse = (anchor_key == "Vivian_Poem")
        g_temp = 0.72 if is_poem_verse else base_temp

        text = g["text"]
        cjk_len = max(1, len(re.findall(r"[\u4e00-\u9fa5a-zA-Z0-9]", text)))
        max_tokens = (
            max(220, min(900, cjk_len * 18 + 120))
            if is_poem_verse
            else max(180, min(1400, cjk_len * 14 + 120))
        )

        wav, sr = engine.synthesize(
            text=text,
            speaker=speaker,
            instruct=g_instruct,
            max_new_tokens=max_tokens,
            temperature=g_temp,
            seed=42,
            anchor_key=anchor_key,
        )
        sr_ref = sr
        wav = trim_silence_and_fade(wav, sr, **trim_kw)
        dur = len(wav) / float(sr)

        if is_poem_verse:
            min_dur = max(0.75, cjk_len * 0.40)
            max_dur = max(5.5, cjk_len * 0.74 + 1.4)
            target_dur = max(1.6, cjk_len * 0.58 + 0.35)
        elif speaker == "Uncle_Fu":
            min_dur = max(0.18, cjk_len * 0.11)
            max_dur = max(4.5, cjk_len * 0.50 + 1.2)
            target_dur = max(0.9, cjk_len * 0.36 + 0.30)
        else:
            min_dur = max(0.18, cjk_len * 0.11)
            max_dur = max(4.2, cjk_len * 0.42 + 1.0)
            target_dur = max(0.8, cjk_len * 0.30 + 0.25)

        if dur < min_dur or dur > max_dur:
            retry_floor = 0.66 if is_poem_verse else 0.68
            for retry_seed, r_temp, r_rep in (
                (143, g_temp, 1.08),
                (256, max(retry_floor, g_temp - 0.03), 1.12),
            ):
                wav_retry, sr_retry = engine.synthesize(
                    text=text,
                    speaker=speaker,
                    instruct=g_instruct,
                    max_new_tokens=max_tokens,
                    temperature=r_temp,
                    repetition_penalty=r_rep,
                    seed=retry_seed,
                    anchor_key=anchor_key,
                )
                wav_retry = trim_silence_and_fade(wav_retry, sr_retry, **trim_kw)
                dur_retry = len(wav_retry) / float(sr_retry)
                if abs(dur_retry - target_dur) < abs(dur - target_dur):
                    wav, sr, dur = wav_retry, sr_retry, dur_retry
                    sr_ref = sr
                if min_dur <= dur <= max_dur:
                    break

        group_kind = g.get("kind") or units[g["unit_indices"][0]].get("kind", "sentence")
        seg_target_db = (
            -17.5
            if group_kind == "subheading"
            else (-18.0 if group_kind in ("title", "author") else -19.0)
        )
        wav = normalize_segment_rms(wav, sr, target_db=seg_target_db)

        if g["mode"] in ("couplet", "block") and len(g["unit_indices"]) > 1:
            sub_spans, conf = align_couplet_audio(wav, sr, g["sub_texts"])
            couplet_confidences.append(conf)
            for u_idx, (rel_s, rel_e) in zip(g["unit_indices"], sub_spans):
                unit_timestamps[u_idx] = [
                    round(cursor_sec + rel_s, 3),
                    round(cursor_sec + rel_e, 3),
                ]
        else:
            u_idx = g["unit_indices"][0]
            unit_timestamps[u_idx] = [
                round(cursor_sec, 3),
                round(cursor_sec + dur, 3),
            ]

        segments_pcm.append(wav)
        cursor_sec += dur

        pause_sec = float(g.get("pause_after", 0.42)) * pause_scale
        if g_idx < len(groups) - 1 and pause_sec > 0.01:
            pause_samples = int(round(pause_sec * sr_ref))
            segments_pcm.append(np.zeros(pause_samples, dtype=np.float32))
            cursor_sec += pause_samples / float(sr_ref)

    if segments_pcm:
        full_wav = np.concatenate(segments_pcm)
        peak = float(np.max(np.abs(full_wav)))
        if peak > 0.94:
            full_wav = (full_wav * (0.92 / peak)).astype(np.float32)
    else:
        full_wav = np.zeros(int(sr_ref * 0.5), dtype=np.float32)
    total_dur = len(full_wav) / float(sr_ref)
    synth_sec = time.perf_counter() - t_start
    rtf = synth_sec / max(0.01, total_dur)

    # Guarantee monotonic non-null bounds inside [0, total_dur]
    for i, ts in enumerate(unit_timestamps):
        if ts is None:
            prev_e = unit_timestamps[i - 1][1] if i > 0 and unit_timestamps[i - 1] else 0.0
            unit_timestamps[i] = [round(prev_e, 3), round(min(total_dur, prev_e + 0.1), 3)]
        else:
            ts[0] = round(max(0.0, min(total_dur, ts[0])), 3)
            ts[1] = round(max(ts[0] + 0.02, min(total_dur, ts[1])), 3)

    mp3_path = AUDIO_OUT_DIR / f"{sid}.mp3"
    encode_mp3_pyav(full_wav, sr_ref, mp3_path, bitrate=bitrate)

    peak_vram_mb = (
        round(engine.torch.cuda.max_memory_allocated() / 1024 / 1024, 1)
        if engine.torch is not None
        else 0.0
    )

    meta = {
        "id": sid,
        "title": entry["title"],
        "volume": entry["volume"],
        "speaker": speaker,
        "instruct": instruct,
        "content_hash": entry.get("content_hash"),
        "unit_count": len(units),
        "engine": engine.backend_name,
        "sample_rate": sr_ref,
        "bitrate": bitrate,
        "duration": round(total_dur, 3),
        "synth_seconds": round(synth_sec, 3),
        "rtf": round(rtf, 3),
        "peak_vram_mb": peak_vram_mb,
        "units_timestamps": unit_timestamps,
        "couplet_confidences": couplet_confidences,
        "status": "ok",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    META_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write_text(META_DIR / f"{sid}.json", json.dumps(meta, ensure_ascii=False, indent=2) + "\n")

    return meta


def classify_audio_state(sid: str, entry: dict) -> str:
    """Classify local audio state against voice_plan entry: 'up_to_date', 'stale', or 'missing'."""
    meta_path = META_DIR / f"{sid}.json"
    mp3_path = AUDIO_OUT_DIR / f"{sid}.mp3"
    if not meta_path.exists() or not mp3_path.exists() or mp3_path.stat().st_size < 512:
        return "missing"
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return "missing"
    if meta.get("status") != "ok":
        return "missing"

    expected_units = len(entry.get("units", []))
    expected_hash = entry.get("content_hash")
    if (
        len(meta.get("units_timestamps", [])) == expected_units
        and bool(expected_hash)
        and meta.get("content_hash") == expected_hash
    ):
        return "up_to_date"
    return "stale"


def is_already_done(sid: str, entry: dict) -> bool:
    return classify_audio_state(sid, entry) == "up_to_date"


def select_target_entries(
    plan_articles: dict[str, dict],
    corpus: list[dict],
    args: argparse.Namespace,
) -> tuple[list[dict], dict]:
    scope: list[dict] = []
    if args.id:
        missing = [sid for sid in args.id if sid not in plan_articles]
        if missing:
            raise ValueError(f"以下文章 ID 不存在: {missing}")
        for sid in args.id:
            scope.append(plan_articles[sid])
    else:
        vol_filter = None
        target = (args.volume or "all").strip()
        if target.lower() != "all":
            if target in SLUG_TO_VOLUME:
                vol_filter = SLUG_TO_VOLUME[target]
            else:
                vol_filter = target
        for story in corpus:
            sid = story["id"]
            entry = plan_articles[sid]
            if vol_filter and entry["volume"] != vol_filter:
                continue
            scope.append(entry)

    missing_cnt = 0
    stale_cnt = 0
    up_to_date_cnt = 0
    reasons: dict[str, str] = {}
    selected: list[dict] = []

    for entry in scope:
        sid = entry["id"]
        state = classify_audio_state(sid, entry)
        if state == "missing":
            missing_cnt += 1
            reasons[sid] = "missing"
            selected.append(entry)
        elif state == "stale":
            stale_cnt += 1
            reasons[sid] = "stale"
            selected.append(entry)
        else:
            up_to_date_cnt += 1
            if args.force:
                reasons[sid] = "force"
                selected.append(entry)

    skipped_cnt = 0 if args.force else up_to_date_cnt
    if args.limit and args.limit > 0:
        selected = selected[: args.limit]

    stats = {
        "total_scope": len(scope),
        "missing": missing_cnt,
        "stale": stale_cnt,
        "skipped": skipped_cnt,
        "reasons": reasons,
    }
    return selected, stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate local Qwen3-TTS MP3s for StarRead")
    parser.add_argument("--volume", default="all", help="Volume slug (e.g. 1a..9b) or 'all'")
    parser.add_argument("--id", nargs="+", help="Specific article ID(s) to synthesize")
    parser.add_argument("--limit", type=int, default=0, help="Max articles to process in this run")
    parser.add_argument("--force", action="store_true", help="Regenerate even if MP3 already exists")
    parser.add_argument("--dry-run", action="store_true", help="Preview plan without loading GPU model")
    parser.add_argument("--engine", choices=["auto", "faster", "sdpa"], default="auto", help="Inference backend")
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR, help="Local model directory")
    parser.add_argument("--pause-scale", type=float, default=1.0, help="Multiplier for inter-sentence pauses")
    parser.add_argument(
        "--bitrate",
        type=int,
        default=DEFAULT_BITRATE,
        help="Target MP3 bitrate in bps (default: 48000; e.g. 48000 / 40000 / 32000)",
    )
    parser.add_argument(
        "--max-seq-len",
        type=int,
        default=DEFAULT_MAX_SEQ_LEN,
        help=f"StaticCache max sequence length for FasterQwen3TTS (default: {DEFAULT_MAX_SEQ_LEN}; fallback: 2048)",
    )
    args = parser.parse_args()

    if not (16000 <= args.bitrate <= 192000):
        print(f"[ERROR] --bitrate 必须在 16000 到 192000 之间，当前为: {args.bitrate}", file=sys.stderr)
        sys.exit(1)
    if args.max_seq_len < 512:
        print(f"[ERROR] --max-seq-len 不能小于 512，当前为: {args.max_seq_len}", file=sys.stderr)
        sys.exit(1)

    if not VOICE_PLAN_PATH.exists():
        print("[ERROR] 未找到 voice_plan.json，请先运行: py -3.12 pipeline/tts/build_voice_plan.py --verify", file=sys.stderr)
        sys.exit(1)

    plan_doc = json.loads(VOICE_PLAN_PATH.read_text(encoding="utf-8"))
    plan_articles = plan_doc["articles"]
    corpus = load_corpus()

    queue, stats = select_target_entries(plan_articles, corpus, args)
    total_q = len(queue)
    print(
        f"[QUEUE] 范围共 {stats['total_scope']} 篇 | 未配音新增 {stats['missing']} 篇 | "
        f"内容变更待重录 {stats['stale']} 篇 | 未变跳过 {stats['skipped']} 篇 | "
        f"本次待执行 {total_q} 篇 (force={args.force}, engine={args.engine}, bitrate={args.bitrate // 1000}kbps)",
        flush=True,
    )

    if args.dry_run:
        if total_q == 0:
            print("[DRY-RUN] 当前范围内所有篇目均已是最新音频，无需合成或重录。")
            return
        total_groups = sum(len(e["synth_groups"]) for e in queue)
        total_chars = sum(len(g["text"]) for e in queue for g in e["synth_groups"])
        print(f"[DRY-RUN] 预计合成组数: {total_groups} | 总汉字/字符数: {total_chars}")
        reasons = stats["reasons"]

        def _fmt_entry(e: dict) -> str:
            r = reasons.get(e["id"], "missing")
            tag = "重录" if r == "stale" else ("强刷" if r == "force" else "新增")
            return (
                f"  - [{tag}] {e['id']} 《{e['title']}》 ({e['volume']}) | 音色={e['speaker']} | "
                f"作者读法={e['author_spoken']} | 组数={len(e['synth_groups'])}"
            )

        if total_q <= 40:
            for e in queue:
                print(_fmt_entry(e))
        else:
            stale_items = [e for e in queue if reasons.get(e["id"]) == "stale"]
            other_items = [e for e in queue if reasons.get(e["id"]) != "stale"]
            for e in stale_items:
                print(_fmt_entry(e))
            for e in other_items[:15]:
                print(_fmt_entry(e))
            if len(other_items) > 15:
                print(f"  ... 其余 {len(other_items) - 15} 篇[新增/强刷]略 ...")
        return

    if total_q == 0:
        build_manifest(verbose=True)
        return

    engine = TTSEngine(engine_mode=args.engine, model_dir=args.model_dir, max_seq_len=args.max_seq_len)
    done_count = 0
    total_audio_sec = 0.0
    total_synth_sec = 0.0
    entry_chars = [sum(len(g["text"]) for g in e["synth_groups"]) for e in queue]
    total_queue_chars = sum(entry_chars)
    done_chars = 0
    manifest_cache, _ = compute_manifest_entries()

    try:
        for idx, entry in enumerate(queue, 1):
            meta = synthesize_article(engine, entry, pause_scale=args.pause_scale, bitrate=args.bitrate)
            done_count += 1
            total_audio_sec += meta["duration"]
            total_synth_sec += meta["synth_seconds"]
            done_chars += entry_chars[idx - 1]
            remaining_chars = max(0, total_queue_chars - done_chars)
            sec_per_char = total_synth_sec / max(1, done_chars)
            eta_min = (remaining_chars * sec_per_char) / 60.0

            print(
                f"[{idx}/{total_q}] {meta['id']} 《{meta['title']}》 | "
                f"{meta['speaker']} | {meta['engine']} | "
                f"音频 {meta['duration']:.1f}s | 耗时 {meta['synth_seconds']:.1f}s | "
                f"RTF={meta['rtf']:.2f} | 峰值显存={meta['peak_vram_mb']:.0f}MB | "
                f"剩余预估={eta_min:.1f}min",
                flush=True,
            )
            manifest_cache[meta["id"]] = {
                "src": f"./starread_data/audio/{meta['id']}.mp3",
                "d": round(float(meta["duration"]), 3),
                "v": meta["speaker"],
                "s": [[round(float(a), 3), round(float(b), 3)] for a, b in meta["units_timestamps"]],
            }
            _write_manifest_file(manifest_cache)
    except KeyboardInterrupt:
        print("\n[PAUSE] 收到中断信号，已保存全部已完成篇目并刷新清单。", flush=True)
    finally:
        build_manifest(verbose=True)
        if done_count > 0:
            avg_rtf = total_synth_sec / max(0.01, total_audio_sec)
            print(
                f"[SUMMARY] 本轮完成 {done_count}/{total_q} 篇 | 总音频 {total_audio_sec/60:.2f} 分钟 | "
                f"总耗时 {total_synth_sec/60:.2f} 分钟 | 平均 RTF={avg_rtf:.3f}",
                flush=True,
            )


if __name__ == "__main__":
    main()
