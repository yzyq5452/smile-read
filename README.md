# SmileRead · 微笑伴读

<div align="center">

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](LICENSE)
[![Build Android APK](https://github.com/yzyq5452/smile-read/actions/workflows/build-android.yml/badge.svg)](https://github.com/yzyq5452/smile-read/actions)
[![Corpus](https://img.shields.io/badge/Corpus-643%20Texts%20%2B%20100%25%20Voice-amber.svg?style=flat-square)](#curated-library)
[![Language](https://img.shields.io/badge/Docs-English%20%7C%20%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-teal.svg?style=flat-square)](README.zh-CN.md)

**A zero-dependency, sensory-inclusive Chinese reading companion for children and learners with Chinese Dyslexia and ADHD — available on Web (Desktop & Mobile) and lightweight Native Android.**

[简体中文文档](README.zh-CN.md) · [English](README.md) · [Android APK (Releases)](https://github.com/yzyq5452/smile-read/releases) · [Deployment Guide (中文)](DEPLOY.md)

</div>

---

## Why SmileRead?

Chinese is a logographic (morphosyllabic) writing system with dense two-dimensional character structures and subtle radical compositions. Learners with **Chinese Dyslexia** or **ADHD** frequently encounter distinct reading barriers:

- **Visual Crowding & Radical Confusion**: Unspaced character blocks make boundary detection difficult and cause left-right or top-bottom radical reversals.
- **Phonological Mapping Gaps**: Unlike alphabetic scripts, Chinese characters do not directly encode pronunciation, slowing decoding and reading fluency.
- **Visual Glare & Attention Fatigue**: Harsh black-on-white contrast and full-page text walls trigger visual stress and distraction during sustained reading.

SmileRead turns reading into a calm, paper-like, multi-sensory experience — running directly in any browser with **no build step**, or installed as a lightweight **Native Android APK** with offline text reading and cached audio streaming.

---

## Core Features

| Feature | Target Need | Implementation |
| :--- | :--- | :--- |
| **Top-Aligned Ruby Pinyin** | Phonological decoding | Standard tone-marked Pinyin rendered above every character via [`pinyin-pro`](starread_data/pinyin-pro.js) with context-aware polyphone correction, toggleable anytime. |
| **Semantic Word Segmentation Spacing** | Visual crowding & phrase parsing | Subtle micro-spacing between multi-character words across **all 643 pre-segmented texts** ([`segments.js`](starread_data/segments.js)), toggleable with smooth FLIP transition. |
| **Sentence-Level Focus Reading Ruler (聚焦尺)** | ADHD line-skipping & distraction | Softly blurs non-focused sentences while keeping the active sentence crisp (defaults to Title on open); supports two-step click (1st click focuses, 2nd click reads aloud), desktop hover preview & arrow keys, and a direct mobile dock toggle. |
| **Compound Radical Highlighting** | Character structure recognition | Vector stroke and radical decomposition ([`strokes_core.js`](starread_data/strokes_core.js) + [`strokes_ext.js`](starread_data/strokes_ext.js), lossless relative SVG paths preloaded in parallel in idle time with CDN fallback) highlighting semantic radicals in warm vermilion (`#C83E2B` / `#F27461`). |
| **Full 643-Story Synced Audio + Slow Mode** | Multi-sensory reinforcement | **643 / 643 stories (40.3 hours)** with sentence-level timestamps ([`audio_manifest.js`](starread_data/audio_manifest.js)), multi-mirror fallback, full-article read-aloud, two-step sentence playback, and expandable **慢速 (0.7x)** toggle. |
| **Large Font Mode & Paper Light/Dark Themes** | Visual ergonomics | One-tap large-type magnification, warm cream paper (`#F7F4ED`), and soft charcoal dark mode (`#171716`), with all preferences persisted across Web and Android. |
| **Mobile-First Bottom Dock & Native Android App** | Phone portrait & landscape comfort | Dedicated mobile bottom bar (`书库` / `朗读+慢速` / `聚焦尺` / `辅读`), compact 4-item assist drawer (`拼音` / `分词` / `偏旁` / `放大`), phone landscape adaptation, draggable library scrollbar, and a lightweight Kotlin WebView Android wrapper ([`android/`](android/)). |
| **643-Text Curated Library & Instant Search** | Grades 1–9 reading | Covers 18 textbook volumes (Grades 1–9, 上/下册) across 7 genres (`school` 285, `poem` 177, `tale` 52, `guwen` 50, `science` 48, `fable` 16, `mengxue` 15), 643 WebP covers, classic quotes ([`quotes.js`](starread_data/quotes.js)), and OpenCC Traditional→Simplified search ([`opencc-t2cn.js`](starread_data/opencc-t2cn.js)). |

---

## Quick Start

### 1. Android App (Phone / Tablet)
- Download the latest signed **`SmileRead-Android.apk`** directly from [GitHub Releases](https://github.com/yzyq5452/smile-read/releases) (~22–28 MB).
- All 643 texts, Pinyin, word segmentation, radical vectors, and covers are bundled **offline** inside the APK; audio streams cleanly on demand and automatically caches to device storage for offline replay.

### 2. Local Desktop / Browser
No Node.js, Python, or build server is needed:

```bash
git clone https://github.com/yzyq5452/smile-read.git
cd smile-read
```

- **Windows**: Double-click [`启动微笑伴读.bat`](启动微笑伴读.bat) or [`index.html`](index.html).
- **macOS / Linux**: Open `index.html` directly in Chrome, Edge, Safari, or Firefox (or run `python3 -m http.server 8080`).

---

## Project Structure

```text
smile-read/
├── index.html                   # Single-file responsive reader (Desktop Rail + Mobile Dock/Sheet)
├── sw.js                        # Persistent Service Worker cache for covers, strokes & fonts
├── 启动微笑伴读.bat              # Windows one-click launcher
├── starread_data/
│   ├── config.js                # Remote audioBaseUrl configuration (decoupled EdgeOne audio host)
│   ├── corpus.js                # 643 curated texts (Grades 1–9)
│   ├── segments.js              # Pre-computed word segmentation data (643/643 verified)
│   ├── strokes_core.js          # Core 2,400 high-frequency vector strokes & radicals (~98.2% text coverage)
│   ├── strokes_ext.js           # Extended 1,972 vector strokes & radicals (100% corpus coverage)
│   ├── quotes.js                # Welcome page classic literary quotes
│   ├── audio_manifest.js        # Sentence-level timestamps & duration manifest (643/643)
│   ├── pinyin-pro.js            # Client-side Pinyin annotation engine
│   ├── opencc-t2cn.js           # Traditional-to-Simplified search converter
│   ├── covers/                  # 643 WebP book covers
│   └── vendor/tailwind.css      # Pre-built local stylesheet (no CDN dependency)
├── android/                     # Lightweight native Kotlin WebView wrapper + Range-safe MP3 disk cache
├── .github/workflows/
│   └── build-android.yml        # Automated GitHub Actions APK build & Releases publisher
└── pipeline/                    # Offline Python segmentation, validation & TTS generation toolchain
```

---

## License

Released under the [MIT License](LICENSE).
