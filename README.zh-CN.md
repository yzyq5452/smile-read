# 微笑伴读 · SmileRead

<div align="center">

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](LICENSE)
[![架构](https://img.shields.io/badge/%E6%9E%B6%E6%9E%84-%E7%BA%AF%E9%9D%99%E6%80%81%E7%BD%91%E9%A1%B5%20%E9%9B%B6%E4%BE%9D%E8%B5%96-emerald.svg?style=flat-square)](#技术架构与目录结构)
[![文库](https://img.shields.io/badge/%E5%86%85%E7%BD%AE%E6%96%87%E5%BA%93-643%20%E7%AF%87%EF%BC%881--9%20%E5%B9%B4%E7%BA%A7%EF%BC%89-amber.svg?style=flat-square)](#内置文库概览)
[![语言](https://img.shields.io/badge/%E6%96%87%E6%A1%A3-English%20%7C%20%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-teal.svg?style=flat-square)](README.md)

**专为中文读写障碍（Dyslexia）与注意缺陷多动障碍（ADHD）儿童设计的零依赖、低感官负荷专注阅读伴侣。**

[English Documentation](README.md) · [简体中文](README.zh-CN.md) · [免费部署与录音挂载指南](DEPLOY.md)

</div>

---

## 为什么需要微笑伴读？

汉字属于二维空间密集的表意文字，与英文等拼音文字相比，**中文读写障碍（Dyslexia）**与 **ADHD** 儿童在阅读时常遇到以下障碍：

- **视觉拥挤与部件混淆**：密密麻麻的字块导致词界不清，容易认错或反转左右/上下偏旁结构。
- **形音转换困难**：汉字无法像拼音文字那样直接“拼读”，需要额外辅助建立字形与读音的联结。
- **眩光与注意分散**：高对比白底黑字容易引发视觉疲劳和走神，影响持续阅读体验。

**微笑伴读（SmileRead）** 采用素雅纸感书卷排版、纯静态零依赖架构——无需安装环境、无需后端服务器，双击即可离线阅读，也可一键免费部署到国内高速边缘节点供网页访问。

---

## 核心功能特性

| 功能模块 | 针对问题 | 实现与说明 |
| :--- | :--- | :--- |
| **汉字正上方标准拼音** | 形音联结辅助 | 基于 [`pinyin-pro`](starread_data/pinyin-pro.js) 自动在每个汉字正上方居中标注带声调拼音，支持工具栏一键开关。 |
| **语义词组微间隔（分词）** | 缓解视觉拥挤、辅助断句 | 全库 **643 篇**课文已全部完成分词与逐字保真校验（[`segments.js`](starread_data/segments.js)），在词与词之间加入柔和微间距，支持一键开关。 |
| **合体字偏旁拆解高亮** | 部件辨识与结构记忆 | 内置矢量笔画与偏旁数据（[`strokes.js`](starread_data/strokes.js)），用朱砂色（`#C83E2B` / `#F27461`）高亮显示偏旁部首，支持一键开关。 |
| **逐句同步语音朗读** | 多感官协同阅读 | 支持「从头朗读全文」与「点击任意一句精准跟读」，播放时当前句柔和底色高亮并自动平滑滚动。音频地址通过 [`starread_data/config.js`](starread_data/config.js) 与主站解耦（本地已生成 424/643 篇；全部 643 篇生成完后配置远程地址即可线上启用）。 |
| **纸感浅色 / 柔暗夜读模式** | 降低眩光与用眼疲劳 | 温和米纸底色（`#F7F4ED`）与柔炭暗夜模式（`#171716`），支持 View Transitions 平滑切换。 |
| **643 篇分龄文库与即时搜索** | 1-9 年级课内外阅读 | 覆盖小学一年级至初中九年级（18 册上下册），支持繁简互通检索（[`opencc-t2cn.js`](starread_data/opencc-t2cn.js)）、年级册次双层筛选、经典名句首页（[`quotes.js`](starread_data/quotes.js)）与「随机一章」。 |
| **纯静态零依赖运行** | 极速打开、离线可用 | 全部界面与数据封装于 `index.html` 与 `starread_data/`，本地直接打开或部署到静态托管平台即可使用。 |

---

## 内置文库概览

[`starread_data/corpus.js`](starread_data/corpus.js) 共收录 **643 篇**完整校验篇目，并配套 643 张 WebP 封面图（[`starread_data/covers/`](starread_data/covers/)）：

- **统编教材课文（`school`）**：285 篇（一年级上册至九年级下册，共 18 册）
- **经典古诗词（`poem`）**：177 篇
- **童话故事（`tale`）**：52 篇
- **古文经典（`guwen`）**：50 篇
- **科普百科（`science`）**：48 篇
- **成语寓言（`fable`）**：16 篇
- **传统蒙学（`mengxue`）**：15 篇

---

## 本地快速启动

无需安装 Node.js 或任何构建工具：

```bash
git clone https://github.com/yzyq5452/smile-read.git
cd smile-read
```

- **Windows 用户**：直接双击 [`启动微笑伴读.bat`](启动微笑伴读.bat) 或 [`index.html`](index.html) 即可在浏览器中打开。
- **macOS / Linux 用户**：直接用浏览器打开 `index.html`（或在目录内运行 `python3 -m http.server 8080`）。

> **本地音频说明**：若本地 `starread_data/audio/` 目录中有已生成的 `.mp3` 文件，通过本地打开 `index.html` 时会自动读取本地音频。

---

## 免费网页部署与后期录音挂载

本项目采用**「前端主站 + 音频静态资源解耦」**的纯免费轻量方案，兼顾中国大陆用户的访问速度与大体积音频扩展：

1. **主站托管（约 30 MB）**：将本仓库关联到 **腾讯云 EdgeOne Pages（免费版）**，无需域名、无需绑卡，国内访问极快，每次 `git push` 自动部署。
2. **全量录音托管（全部 643 篇预计约 840 MB）**：等剩余录音全部生成完毕后，把 `starread_data/audio/` 单独部署到同一个 EdgeOne 账号下的第二个静态项目（或对象存储），再修改 [`starread_data/config.js`](starread_data/config.js) 中的 `audioBaseUrl` 一行配置并推送即可生效。

详细图文操作步骤见：**[DEPLOY.md（免费部署与录音挂载完整指南）](DEPLOY.md)**。

---

## 技术架构与目录结构

```text
smile-read/
├── index.html                   # 完整单文件阅读器界面与前端交互逻辑
├── 启动微笑伴读.bat              # Windows 一键启动脚本
├── starread_data/
│   ├── config.js                # 远程音频基础地址配置（audioBaseUrl）
│   ├── corpus.js                # 643 篇分级文库数据
│   ├── segments.js              # 全库分词静态数据（643/643 已校验）
│   ├── strokes.js               # 汉字矢量笔画与偏旁拆解数据
│   ├── quotes.js                # 首页每日名句库
│   ├── audio_manifest.js        # 音频时长与逐句时间戳清单
│   ├── pinyin-pro.js            # 离线拼音标注引擎
│   ├── opencc-t2cn.js           # 繁简转换检索支持
│   ├── covers/                  # 643 张 WebP 书库封面
│   └── vendor/tailwind.css      # 预编译本地样式（无外部 CDN 依赖）
└── pipeline/                    # 离线 Python 数据处理、分词校验与 TTS 配音流水线
    ├── common.py                # 分册映射与公共语料读写
    ├── build.py                 # 打包生成 segments.js 并更新 corpus.js
    ├── validate.py              # 校验分词格式与逐字保真度
    ├── build_strokes.py         # 构建偏旁与矢量笔画数据集
    ├── compress_assets.py       # 保持时长不变的 MP3 压缩与封面压缩工具
    ├── seg/                     # 已校验的分篇分词 JSON（643 篇）
    └── tts/                     # TTS 合成、强制时间戳对齐与清单构建脚本
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
