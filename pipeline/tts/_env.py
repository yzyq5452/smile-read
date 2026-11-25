# -*- coding: utf-8 -*-
"""
pipeline/tts/_env.py
Shared environment bootstrapper for StarRead TTS scripts.

Automatically wires D-drive user site-packages (`D:\\dyslexia_adhd_helper\\.tts-env`),
CUDA/Torch DLL search paths, and D-drive cache directories so users can simply
invoke `py -3.12 pipeline/tts/<script>.py` without manual env vars.
"""
from __future__ import annotations

import os
import site
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

TTS_USER_BASE = ROOT_DIR / ".tts-env"
CACHE_DIR = ROOT_DIR / ".cache"
MODELS_ROOT = ROOT_DIR / "models" / "qwen3-tts"
TTS_DIR = ROOT_DIR / "pipeline" / "tts"
META_DIR = TTS_DIR / "meta"
ANCHORS_DIR = TTS_DIR / "anchors"
VOICE_PLAN_PATH = TTS_DIR / "voice_plan.json"
AUDIO_OUT_DIR = ROOT_DIR / "starread_data" / "audio"
AUDIO_MANIFEST_JS_PATH = ROOT_DIR / "starread_data" / "audio_manifest.js"

DEFAULT_MODEL_DIR = MODELS_ROOT / "Qwen3-TTS-12Hz-1.7B-CustomVoice"
DEFAULT_TOKENIZER_DIR = MODELS_ROOT / "Qwen3-TTS-Tokenizer-12Hz"


def bootstrap() -> None:
    """Attach D-drive site-packages, DLL directories, and D-drive caches."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    os.environ.setdefault("PYTHONUSERBASE", str(TTS_USER_BASE))
    os.environ.setdefault("PIP_CACHE_DIR", str(CACHE_DIR / "pip"))
    os.environ.setdefault("MODELSCOPE_CACHE", str(CACHE_DIR / "modelscope"))
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    # Keep existing ~/.cache/huggingface so faster-whisper-small is reused offline without re-downloading.

    ver_tag = f"Python{sys.version_info.major}{sys.version_info.minor}"
    candidate_sites = [
        TTS_USER_BASE / ver_tag / "site-packages",
        TTS_USER_BASE / "Python312" / "site-packages",
    ]
    for site_dir in candidate_sites:
        if site_dir.exists():
            site_str = str(site_dir)
            if site_str not in sys.path:
                site.addsitedir(site_str)
            dll_dirs = [
                site_dir / "torch" / "lib",
                site_dir / "torchaudio" / "lib",
                site_dir / "ctranslate2",
                site_dir / "av.libs",
                site_dir / "scipy.libs",
                site_dir / "numpy.libs",
            ]
            if hasattr(os, "add_dll_directory"):
                for dll_dir in dll_dirs:
                    if dll_dir.exists():
                        os.add_dll_directory(str(dll_dir))


bootstrap()
