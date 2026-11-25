# SmileRead · 微笑伴读

<div align="center">

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](LICENSE)
[![Architecture](https://img.shields.io/badge/Architecture-Pure%20Static%20HTML%2FJS-emerald.svg?style=flat-square)](#architecture)
[![Corpus](https://img.shields.io/badge/Corpus-643%20Chinese%20Texts%20(G1--G9)-amber.svg?style=flat-square)](#curated-library)
[![Language](https://img.shields.io/badge/Docs-English%20%7C%20%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-teal.svg?style=flat-square)](README.zh-CN.md)

**A zero-dependency, sensory-inclusive Chinese reading companion designed for children and learners with Chinese Dyslexia and ADHD.**

[简体中文文档](README.zh-CN.md) · [English](README.md) · [Free Deployment & Audio Mounting Guide (中文)](DEPLOY.md)

</div>

---

## Why SmileRead?

Chinese is a logographic (morphosyllabic) writing system with dense two-dimensional character structures and subtle radical compositions. Learners with **Chinese Dyslexia** or **ADHD** frequently encounter distinct reading barriers:

- **Visual Crowding & Radical Confusion**: Unspaced character blocks make boundary detection difficult and cause left-right or top-bottom radical reversals.
- **Phonological Mapping Gaps**: Unlike alphabetic scripts, Chinese characters do not directly encode pronunciation, slowing decoding and reading fluency.
- **Visual Glare & Attention Fatigue**: Harsh black-on-white contrast triggers visual stress and distraction during sustained reading.

SmileRead turns reading into a calm, paper-like, multi-sensory experience — running directly in any browser with **no installation, no build step, and no backend required**.

---

## Core Features

| Feature | Target Need | Implementation |
| :--- | :--- | :--- |
| **Top-Aligned Ruby Pinyin** | Phonological decoding | Standard tone-marked Pinyin rendered cleanly above every character via [`pinyin-pro`](starread_data/pinyin-pro.js), with one-click toggle. |
| **Semantic Word Segmentation Spacing** | Visual crowding & phrase parsing | Subtle micro-spacing between multi-character words across **all 643 pre-segmented texts** ([`segments.js`](starread_data/segments.js)), with one-click toggle. |
| **Compound Radical Highlighting** | Character structure recognition | Vector stroke and radical decomposition ([`strokes.js`](starread_data/strokes.js)) highlighting semantic radicals in warm vermilion (`#C83E2B` / `#F27461`), with one-click toggle. |
| **Sentence-Synced Audio Read-Aloud** | Multi-sensory reinforcement | Full-article read-aloud and click-any-sentence precision playback with auto-scrolling active-sentence highlighting ([`audio_manifest.js`](starread_data/audio_manifest.js)). Decoupled via [`starread_data/config.js`](starread_data/config.js) (424/643 generated locally; online audio mounts once 643/643 finish). |
| **Paper-Like Light & Soft Dark Modes** | Visual ergonomics | Warm cream paper palette (`#F7F4ED`) and soft charcoal dark mode (`#171716`) with smooth View Transitions. |
| **643-Text Curated Library & Search** | Grades 1–9 reading | Covers 18 textbook volumes (Grades 1–9, 上/下册) across 7 genres (`school`, `poem`, `tale`, `guwen`, `science`, `fable`, `mengxue`), 643 WebP covers, classic literary quotes ([`quotes.js`](starread_data/quotes.js)), instant search with Traditional-to-Simplified conversion ([`opencc-t2cn.js`](starread_data/opencc-t2cn.js)), and **Random Chapter (随机一章)**. |
| **Zero-Install Pure Static Design** | Accessibility & offline use | Pure `index.html` + static `starread_data/` assets — works offline via `file://` or on any static CDN. |

---

## Curated Library

The built-in corpus ([`starread_data/corpus.js`](starread_data/corpus.js)) contains **643 verified Chinese texts**:

- **School Textbooks (`school`)**: 285 texts across Grades 1–9 (18 volumes)
- **Classical Poems (`poem`)**: 177 poems
- **Fairy Tales & Stories (`tale`)**: 52 stories
- **Classical Prose (`guwen`)**: 50 passages
- **Science & Nature (`science`)**: 48 articles
- **Idioms & Fables (`fable`)**: 16 fables
- **Enlightenment Classics (`mengxue`)**: 15 texts

---

## Quick Start (Local)

No Node.js, Python, or build server is needed to run the reader:

```bash
git clone https://github.com/yzyq5452/smile-read.git
cd smile-read
```

- **Windows**: Double-click [`启动微笑伴读.bat`](启动微笑伴读.bat) or [`index.html`](index.html).
- **macOS / Linux**: Open `index.html` directly in Chrome, Edge, Safari, or Firefox (or run `python3 -m http.server 8080`).

> **Note on Local Audio**: If you place generated `.mp3` files under `starread_data/audio/`, opening `index.html` locally automatically loads them from `./starread_data/audio/`.

---

## Free Deployment & Audio Architecture

SmileRead separates **lightweight static web assets (~30 MB)** from **bulk audio files (~840 MB for all 643 stories at 48 kbps MP3)** so the repository stays fast and 100% free to host:

1. **Main Web App**: Connect this GitHub repository to **Tencent EdgeOne Pages (Free Plan)** for fast HTTPS access in Mainland China and worldwide (zero domain or credit card required).
2. **Audio Files**: When all 643 MP3 recordings are generated, upload `starread_data/audio/` to a dedicated static project (e.g., a second EdgeOne Pages project) and set `audioBaseUrl` in [`starread_data/config.js`](starread_data/config.js).
3. See [`DEPLOY.md`](DEPLOY.md) for the complete step-by-step Chinese deployment and audio mounting guide.

---

## Project Structure

```text
smile-read/
├── index.html                   # Complete single-file reader UI & application logic
├── 启动微笑伴读.bat              # Windows one-click launcher
├── starread_data/
│   ├── config.js                # Remote audioBaseUrl configuration (decoupled hosting)
│   ├── corpus.js                # 643 curated texts (Grades 1–9)
│   ├── segments.js              # Pre-computed word segmentation data (643/643 verified)
│   ├── strokes.js               # Vector strokes & radical decomposition data
│   ├── quotes.js                # Welcome page classic literary quotes
│   ├── audio_manifest.js        # Sentence-level timestamps & duration manifest
│   ├── pinyin-pro.js            # Client-side Pinyin annotation engine
│   ├── opencc-t2cn.js           # Traditional-to-Simplified search converter
│   ├── covers/                  # 643 WebP book covers
│   └── vendor/tailwind.css      # Pre-built local stylesheet (no CDN dependency)
└── pipeline/                    # Offline Python data processing, segmentation & TTS scripts
    ├── common.py                # Volume mappings & corpus helpers
    ├── build.py                 # Generates segments.js & updates corpus.js
    ├── validate.py              # Verifies segmentation schema & character fidelity
    ├── build_strokes.py         # Builds radical & stroke dataset
    ├── compress_assets.py       # Duration-preserving MP3 & cover compression
    ├── seg/                     # Verified per-article segmentation JSONs (643 files)
    └── tts/                     # TTS synthesis, forced alignment & manifest builder
```

---

## License

Released under the [MIT License](LICENSE).
