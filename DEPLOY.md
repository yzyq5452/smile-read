# 微笑伴读（SmileRead）网页部署、更新与安卓打包指南

本项目采用**「轻量前端主站 + 独立静态音频仓库 + 轻量原生安卓端」**架构：
- **网页主站**（约 30 MB）：GitHub `yzyq5452/smile-read` + **腾讯云国际站 EdgeOne Pages**（或永久免过期的 GitHub Pages 镜像 `https://yzyq5452.github.io/smile-read/`）。
- **全量录音**（643 / 643 篇，48kbps MP3 约 830 MB，单文件最大 6.6 MB）：单独托管于 [`yzyq5452/smile-read-audio`](https://github.com/yzyq5452/smile-read-audio)（GitHub Pages CDN：`https://yzyq5452.github.io/smile-read-audio`，支持永久 HTTPS 与 Range 分段拖拽，不撑大主仓库）。
- **安卓客户端**：纯原生 Kotlin WebView 工程（[`android/`](android/)），由 GitHub Actions 云端自动构建签名 APK 并发布至 [GitHub Releases](https://github.com/yzyq5452/smile-read/releases)。

---

## 一、腾讯云国际站 EdgeOne Pages 网站更新方法

如果你之前已在 **腾讯云国际站（EdgeOne Pages / edgeone.ai）** 绑定过 `yzyq5452/smile-read` 仓库：

### 1. 自动更新（默认已开启）
- EdgeOne Pages 绑定 GitHub 仓库后，默认开启 **Git Push 自动部署**。
- 当代码推送到 `main` 分支后，等待约 **20–60 秒** 刷新你的线上页面，即可看到最新版（包含手机专属界面、聚焦尺、0.7x 慢速、大字模式及全量 643 篇朗读）。

### 2. 如何确认状态或手动触发重新部署（Redeploy）
1. 登录腾讯云国际站 EdgeOne 控制台（<https://console.tencentcloud.com/edgeone/pages> 或 <https://edgeone.ai>）。
2. 点进你的 **`smile-read`** 项目。
3. 查看 **Deployments（部署记录）** 列表顶部最新一条记录的 Commit 与状态（显示 `Success` 即已上线）。
4. 若顶部没有出现最新 Commit：
   - 点击项目内的 **Redeploy（重新部署）** 即可立即拉取最新代码发布；
   - 进入 **Settings → Git / Build Settings**，确认 **Auto Deploy / Production Branch (`main`)** 已开启，以后每次 `git push` 都会全自动同步。

> **关于 EdgeOne 默认域名有效期的提示**：EdgeOne Pages 未绑定自定义域名时分配的 `*.edgeone.cool` 属于 3 小时临时预览链接（带 `eo_token`/`eo_time` 参数，过期会提示 401）。如果你没有绑定自己的域名，可以直接使用我们为你同步开启的永久免费地址：<https://yzyq5452.github.io/smile-read/>；如果你将来绑定了自己的域名，把 `smile-read` 和 `smile-read-audio` 都绑定自定义域名即可永久无令牌访问。

---

## 二、全量 643 篇录音与国内免代理加速配置

全量音频已永久托管在独立公开仓库的 GitHub Pages 上，并由 [`starread_data/config.js`](starread_data/config.js) 配置按国内直连实测优先级排序的多镜像回退列表 `audioBaseUrls`（支持 HTTP 200 与 Range 206，单节点失败或超时自动切换下一镜像）：

- `https://fastly.jsdelivr.net/gh/yzyq5452/smile-read-audio@main`（主 CDN，稳定性高）
- `https://cdn.jsdmirror.com/gh/yzyq5452/smile-read-audio@main`（国内节点加速）
- `gh-proxy` 系列直连镜像（`v6.gh-proxy.org` / `gh-proxy.org` / `gh-proxy.com` / `hk.gh-proxy.com`）
- `https://yzyq5452.github.io/smile-read-audio`（源站最终兜底，同时保留兼容字段 `audioBaseUrl`）

- 在本地双击 [`index.html`](index.html) 或 [`启动微笑伴读.bat`](启动微笑伴读.bat) 时，仍会自动读取本地 `./starread_data/audio/`。
- 在线上网页或安卓 APK 中打开时，会按 `audioBaseUrls` 顺序拉取对应篇目的 `.mp3` 播放（安卓端还会在后台把已听过的音频自动缓存到手机本地）。
- **免自定义域名静态主站建议**：除 GitHub Pages 外，可将 `yzyq5452/smile-read` 直接接入 **Netlify**（`*.netlify.app`，空 Build command、Publish directory 设为 `.`）作为国内免翻墙免费主站入口；**偏旁笔画库已无损压缩并均衡拆分为 [`strokes_core.js`](starread_data/strokes_core.js)（约 3.05 MB，覆盖 98.2% 高频字）与 [`strokes_ext.js`](starread_data/strokes_ext.js)（约 2.99 MB，补齐全部生僻字）**，空闲时并行静默预载并支持多节点容错；书库封面采用同源优先单图加载、滚动前瞻预取与 Service Worker（[`sw.js`](sw.js)）持久化缓存。
- **关于已同步上传的 EdgeOne 音频项目 `smile-read-audio`（项目 ID：`makers-ajfioayam6pg`）**：全部 643 篇录音也已完整上传至该 EdgeOne 项目；如果你以后购买了自定义域名并在 EdgeOne 控制台绑定到该项目，只需把自定义域名加到 [`starread_data/config.js`](starread_data/config.js) 的 `audioBaseUrls` 首位即可一键切换。

---

## 三、安卓 APK 云端自动编译与安装

- 每次推送到 `main` 分支（或手动在仓库 **Actions → Build Android APK → Run workflow** 点击触发），GitHub Actions 会自动：
  1. 将根目录的 `index.html` 与 `starread_data/`（自动排除 `audio/`）同步进 APK 资源目录；
  2. 编译混淆并签名生成 **`SmileRead-Android.apk`**（约 22–28 MB）；
  3. 自动发布到仓库的 **[GitHub Releases](https://github.com/yzyq5452/smile-read/releases)** 页面。
- 在安卓手机浏览器打开 Releases 页面，直接下载 `SmileRead-Android.apk` 点击安装即可。
