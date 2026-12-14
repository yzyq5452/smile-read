# 微笑伴读 · SmileRead

<div align="center">

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](LICENSE)
[![Build Android APK](https://github.com/yzyq5452/smile-read/actions/workflows/build-android.yml/badge.svg)](https://github.com/yzyq5452/smile-read/actions)
[![内置文库](https://img.shields.io/badge/%E5%86%85%E7%BD%AE%E6%96%87%E5%BA%93-643%20%E7%AF%87%20%C2%B7%20100%25%20%E9%85%8D%E9%9F%B3-amber.svg?style=flat-square)](#内置文库概览)
[![语言](https://img.shields.io/badge/%E6%96%87%E6%A1%A3-English%20%7C%20%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-teal.svg?style=flat-square)](README.md)

**专为中文读写障碍（Dyslexia）与注意缺陷多动障碍（ADHD）儿童设计的零依赖、低感官负荷专注阅读伴侣，支持网页端（桌面/手机）与轻量原生安卓 App。**

[English Documentation](README.md) · [简体中文](README.zh-CN.md) · [安卓 APK 下载 (Releases)](https://github.com/yzyq5452/smile-read/releases) · [部署与更新指南](DEPLOY.md)

</div>

---

## 为什么需要微笑伴读？

汉字属于二维空间密集的表意文字，与英文等拼音文字相比，**中文读写障碍（Dyslexia）**与 **ADHD** 儿童在阅读时常遇到以下障碍：

- **视觉拥挤与部件混淆**：密密麻麻的字块导致词界不清，容易认错或反转左右/上下偏旁结构。
- **形音转换困难**：汉字无法像拼音文字那样直接“拼读”，需要额外辅助建立字形与读音的联结。
- **眩光、跳行与注意分散**：高对比白底黑字与整页长文容易引发视觉疲劳、串行与走神。

**微笑伴读（SmileRead）** 采用素雅纸感书卷排版、纯静态零依赖架构——无需服务器即可本地运行，也可免费部署在国内边缘节点访问，并配套约 22–28 MB 的轻量原生安卓应用。

---

## 核心功能特性

| 功能模块 | 针对问题 | 实现与说明 |
| :--- | :--- | :--- |
| **汉字正上方拼音 + 多音字纠偏** | 形音联结辅助 | 基于 [`pinyin-pro`](starread_data/pinyin-pro.js) 与语境多音字规则，在汉字正上方居中标注标准带调拼音，支持一键开关。 |
| **语义词组微间隔（分词）** | 缓解视觉拥挤、辅助断句 | 全库 **643 篇**课文已全部完成分词与逐字保真校验（[`segments.js`](starread_data/segments.js)），在词间加入柔和微间距并带平滑过渡动画。 |
| **句级聚焦阅读尺（聚焦尺）** | 防跳行与 ADHD 专注引导 | 柔和虚化当前焦点句之外的上下段落；打开课文默认聚焦标题，支持双步点击（首击聚焦、再击朗读）、桌面端悬停预览与方向键切句，手机端底栏一键开关聚焦尺。 |
| **合体字偏旁拆解高亮** | 部件辨识与结构记忆 | 内置无损压缩矢量笔画与偏旁数据（均衡双层 [`strokes_core.js`](starread_data/strokes_core.js) + [`strokes_ext.js`](starread_data/strokes_ext.js)，空闲并行预载并支持多节点容错），用朱砂色（`#C83E2B` / `#F27461`）高亮偏旁部首。 |
| **643 篇全量逐句朗读 + 慢速** | 多感官协同阅读 | 全部 **643 / 643 篇（总计 40.3 小时）**课文均已生成高品质语音与逐句时间戳（[`audio_manifest.js`](starread_data/audio_manifest.js)），支持多镜像自动回退、从头朗读、双步点句精准跟读与朗读时展开 **慢速（0.7x）**。 |
| **正文一键放大与纸感明暗模式** | 降低眩光与用眼疲劳 | 一键放大正文字号，温和米纸底色（`#F7F4ED`）与柔炭夜读模式（`#171716`）平滑切换，全部偏好跨网页与安卓端持久化记忆。 |
| **手机端专属阅读界面 & 轻量安卓 App** | 移动端单手/横竖屏舒适体验 | 手机端配备极简专注底栏（`书库` / `朗读+慢速` / `聚焦尺` / `辅读`）、紧凑 4 项辅读抽屉（`拼音` / `分词` / `偏旁` / `放大`）、横屏适配与可拖拽右侧滑块的书库；原生安卓工程（[`android/`](android/)）内置全部离线文字与封面，音频自动边听边缓存。 |
| **643 篇分龄文库与即时搜索** | 1-9 年级课内外阅读 | 覆盖统编语文 1-9 年级 18 册（`school` 285、`poem` 177、`tale` 52、`guwen` 50、`science` 48、`fable` 16、`mengxue` 15），支持繁简互通检索（[`opencc-t2cn.js`](starread_data/opencc-t2cn.js)）、643 张 WebP 封面与「随机一章」。 |

---

## 快速开始

### 1. 安卓手机 / 平板安装
- 前往仓库的 [GitHub Releases](https://github.com/yzyq5452/smile-read/releases) 直接下载最新已签名的 **`SmileRead-Android.apk`**（约 22–28 MB）。
- 安装包内置全部 643 篇课文、拼音、分词、偏旁与封面，**无网也能流畅阅读**；语音朗读通过边缘节点按需播放，并会自动缓存到手机本地，听过的课文离线也能重听。

### 2. 本地桌面 / 浏览器运行
无需安装 Node.js 或任何构建工具：

```bash
git clone https://github.com/yzyq5452/smile-read.git
cd smile-read
```

- **Windows 用户**：直接双击 [`启动微笑伴读.bat`](启动微笑伴读.bat) 或 [`index.html`](index.html) 即可在浏览器中打开。
- **macOS / Linux 用户**：直接用浏览器打开 `index.html`（或在目录内运行 `python3 -m http.server 8080`）。

---

## 技术架构与目录结构

```text
smile-read/
├── index.html                   # 响应式单文件阅读器（桌面侧栏 + 手机专属底栏/抽屉）
├── sw.js                        # 持久化 Service Worker（缓存书库封面、笔画库与字体）
├── 启动微笑伴读.bat              # Windows 一键启动脚本
├── starread_data/
│   ├── config.js                # 远程音频基础地址配置（audioBaseUrl）
│   ├── corpus.js                # 643 篇分级文库数据
│   ├── segments.js              # 全库分词静态数据（643/643 已校验）
│   ├── strokes_core.js          # 高频 2400 字矢量笔画与偏旁拆解数据（覆盖约 98.2% 文本字频）
│   ├── strokes_ext.js           # 扩展 1972 字矢量笔画与偏旁拆解数据（补齐 100% 语料用字）
│   ├── quotes.js                # 首页每日名句库
│   ├── audio_manifest.js        # 全量 643 篇音频时长与逐句时间戳清单
│   ├── pinyin-pro.js            # 离线拼音标注引擎
│   ├── opencc-t2cn.js           # 繁简转换检索支持
│   ├── covers/                  # 643 张 WebP 书库封面
│   └── vendor/tailwind.css      # 预编译本地样式（无外部 CDN 依赖）
├── android/                     # 轻量原生 Kotlin WebView 安卓工程（含 MP3 磁盘缓存与状态栏适配）
├── .github/workflows/
│   └── build-android.yml        # GitHub Actions 云端自动编译并发布 APK 到 Releases
└── pipeline/                    # 离线 Python 数据处理、分词校验与 TTS 配音流水线
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
