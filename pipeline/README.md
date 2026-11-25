# 微笑伴读（StarRead）分词流水线说明文档 (`pipeline/`)

本目录包含面向读写障碍/ADHD 儿童语文阅读器的**「原文导出 + 分词校验 + 静态数据打包」**工具链。

## 目录结构

```text
pipeline/
├── README.md                 # 本流程说明文档
├── common.py                 # 公共基础库（册次映射、语料读写、标点集合）
├── export_volume.py          # 步骤 1：按册导出待分词原文清单
├── validate.py               # 步骤 2：校验 Schema、标点附着、无纯标点词及逐字保真
├── build.py                  # 步骤 3：打包生成 segments.js 并更新 corpus.js
├── seg/                      # 按册存放分词 JSON 文件 (1a..9b/<id>.json)
├── work/                     # 中间工作目录（导出清单 <slug>_source.json）
└── backup/                   # build.py 写前自动生成的带时间戳数据备份
```

## 操作流程

### 1. 导出分册原文清单 (`export_volume.py`)
导出指定册次的所有课文原文（去空白文本、段落数组、段落数）到 `pipeline/work/<slug>_source.json`：

```powershell
# 导出一年级上册 (1a)
py pipeline/export_volume.py 1a

# 导出全部 18 册 (1a ~ 9b)
py pipeline/export_volume.py all
```

### 2. 分词与格式校验 (`validate.py`)
将分词结果按 JSON 格式写入 `pipeline/seg/<slug>/<id>.json`（`status` 设为 `"segmented"`），随后运行校验器：

```powershell
# 校验一整册
py pipeline/validate.py 1a

# 校验单篇课文
py pipeline/validate.py pep-g1-001

# 校验全库所有已分词文件
py pipeline/validate.py all
```

### 3. 构建前端生产数据 (`build.py`)
汇总所有已分词篇目，先自动备份现有生产数据到 `pipeline/backup/<YYYYMMDD_HHMMSS>/`，然后生成/更新前端静态数据文件：

```powershell
py pipeline/build.py
```
- 生成 `starread_data/segments.js`（`window.STARREAD_SEGMENTS`）。
- 增量重写 `starread_data/corpus.js` 中已分词篇目的 `x` 字段（词以空格连接、段以 `\n` 连接），未分词篇目原样保留。
