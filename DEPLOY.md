# 微笑伴读（SmileRead）免费上线与录音挂载指南

本指南面向**零域名、零绑卡、全免费、中国大陆快速访问**的需求设计，采用**「主站与录音解耦」**架构：
- **网页主站**（约 30 MB）：GitHub + **腾讯云 EdgeOne Pages 免费版**（自动部署，国内秒开）。
- **全量录音**（当前已完成 424/643 篇约 422 MB；全部 643 篇 48kbps MP3 预计约 **840 MB**，单文件最大约 6.6 MB）：与主仓库隔离存放，避免 GitHub 仓库臃肿，等全部录完后一键挂载。

---

## 一、今天立即上线纯阅读版（全免费 · 国内快）

> 当前线上配置中 `starread_data/config.js` 的 `audioBaseUrl` 为空，因此线上网页会自动隐藏尚未托管音频的「朗读」按钮，不会出现报错或 404；而你本地双击 `index.html` 时仍可正常试听已生成的录音。

### 部署步骤（约 3 分钟）

1. 打开 **腾讯云 EdgeOne Pages** 控制台：
   - 国际站入口（免备案、支持 GitHub 账号直接登录）：<https://edgeone.ai>（进入后选择 **Pages**）
   - 或腾讯云国内控制台 EdgeOne Pages（若有腾讯云账号）
2. 使用 **GitHub 账号登录** 并授权访问你的仓库 `yzyq5452/smile-read`。
3. 点击 **Create Project（创建项目） → Connect to Git（连接 Git 仓库）**，选择 `yzyq5452/smile-read`。
4. **构建配置**（本项目为纯静态 HTML，无需构建）：
   - **Framework Preset（框架预设）**：`Other` / `None`（纯静态）
   - **Build Command（构建命令）**：**留空**
   - **Output Directory（输出目录）**：填 `.`（或留空，即仓库根目录）
5. 点击 **Deploy（部署）**，等待约 10–30 秒，即可获得一个免费 HTTPS 网址（如 `https://smile-read-xxx.edgeone.app`）。
6. 以后只要你往 GitHub `main` 分支推送更新，EdgeOne Pages 会自动重新构建上线。

---

## 二、等全部 643 篇录音生成完毕后，放到哪里 & 如何上线？

### 1. 放到哪里？（最优免费方案）

推荐放到**同一个 EdgeOne 账号下新建的第 2 个独立静态项目**（例如命名为 `smile-read-audio`）：
- **为什么完全够用且免费？**
  - EdgeOne Pages 免费版提供 **5 GB 总存储空间**、**单文件最大 25 MB**、**单项目最多 20,000 个文件**，支持 **40 个项目**。
  - 微笑伴读全量 643 篇录音（48 kbps MP3）预计总计约 **840 MB**，单篇最大约 **6.6 MB**，文件数 643 个，全部远低于免费版上限。
  - 与主站同样走 EdgeOne 边缘节点，国内用户播放音频延迟极低、不需要购买域名、不需要绑定信用卡。
- **为什么不直接塞进主 GitHub 仓库？**
  - 840 MB 二进制音频会撑大 Git 仓库，导致每次拉取、提交和网页自动部署变慢。拆分成「主站项目 + 音频项目」后，改页面只需几秒部署，音频单独存放互不拖累。

### 2. 录音全部生成完后的操作步骤（4 步搞定）

#### 第 1 步：确认 643 篇录音已全部生成并更新清单
在项目根目录运行：
```powershell
py pipeline/tts/build_manifest.py --status
```
确认输出显示 **`643 / 643 篇 (100.0%)`**，且 `starread_data/audio_manifest.js` 已是最新版本。

#### 第 2 步：把 `starread_data/audio/` 文件夹上传到独立的 EdgeOne 音频项目
以下两种方式任选其一（推荐方式 A，适合 643 个文件批量上传）：

- **方式 A：用 EdgeOne CLI 一条命令上传（最稳）**
  1. 确保本机已安装 Node.js，全局安装 EdgeOne CLI：
     ```powershell
     npm install -g edgeone
     ```
  2. 登录 EdgeOne：
     ```powershell
     edgeone login
     ```
  3. 只把音频目录部署成一个独立静态项目（如 `smile-read-audio`）：
     ```powershell
     edgeone pages deploy starread_data/audio -n smile-read-audio
     ```
  4. 命令完成后会输出音频站点的免费 HTTPS 地址，例如：
     `https://smile-read-audio.edgeone.app`

- **方式 B：网页端拖拽上传（EdgeOne Pages Direct Upload）**
  在 EdgeOne Pages 控制台新建一个项目（选择 **Direct Upload / 直接上传**），把本地 `starread_data/audio/` 文件夹整体拖进去部署，记下分配的访问域名。

> **小验证**：在浏览器里访问 `https://你的音频域名/pep-g1-001.mp3`，如果能直接播放或下载第一课的录音，说明音频托管已就绪！

#### 第 3 步：在主站配置中填入音频域名
打开仓库里的 [`starread_data/config.js`](starread_data/config.js)，把 `audioBaseUrl` 改成你的音频项目域名（**注意末尾不要加斜杠 `/` **）：

```js
window.STARREAD_CONFIG = {
  audioBaseUrl: 'https://smile-read-audio.edgeone.app',
  preferRemoteOnLocal: false,
};
```

#### 第 4 步：仅推送配置与清单到 GitHub（不传 MP3）
```powershell
git add starread_data/config.js starread_data/audio_manifest.js
git commit -m "feat: mount full 643-story audio"
git push
```
主站关联的 EdgeOne Pages 会在几十秒内自动更新，线上所有 643 篇课文即刻解锁「从头朗读」和「点句精准跟读」！

---

## 三、未来访问量极大时的平滑升级方案

如果以后网站访问量非常大、需要专业对象存储带宽，只需把 `starread_data/audio/` 里的 MP3 上传到以下任意服务，然后把 [`starread_data/config.js`](starread_data/config.js) 里的 `audioBaseUrl` 改掉即可（前端代码一行都不用改）：

1. **Cloudflare R2**（若有自定义域名与外币卡验证）：永久免费 10 GB 存储 + **无限免流量费**。
2. **腾讯云 COS / 阿里云 OSS / 七牛云**（若有已备案域名）：国内 CDN 分发最稳，新账号通常有免费存储/流量包。
