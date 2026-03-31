# Piper 离线 TTS（VITS / ONNX）

**不支持自然的中英文混读。** 每次合成只用 **一个** Piper 音色，音素体系也基本对应 **一种主语言**：选 **中文音色** 时，句中的英文往往按中文规则硬念，听感怪；选 **英文音色** 时，中文通常无法正确朗读。需要一句里中英文都自然，请 **分段换音色各生成再拼接**，或换 **多语 / 大模型 TTS**（不在本 Demo 范围内）。

## 简介

这个 Demo 演示如何用 **Piper** 在本机把 **单语言为主的** 文字转成 `.wav`（例如整段中文或整段英文）。仓库**根目录**是 **pnpm + Vite + TypeScript** 的网页前端；**`server/`** 里是 Python：**FastAPI**、`piper-tts`、命令行合成脚本、音色列表与下载缓存。模型是 **ONNX**，推理走 **onnxruntime**（默认用 **`piper-tts`**），也可选官方 **`piper` 可执行文件**（macOS 上部分发布包缺 `.dylib`，不一定能直接跑）。

## 快速开始

### 环境要求

建议 **Python 3.10–3.12**（例如 3.11），以及 **Node.js + pnpm**（freewind Node Demo 默认用 pnpm）。前端 `pnpm run dev` 使用 **`vite --host --open`**。

### 一次性：安装依赖

依赖安装由 **`predev`** 负责（shell：`scripts/predev.sh`）：创建/校验 **`server/.venv`**、安装 **`server/requirements.txt`**，再在根目录 **`pnpm install`**。执行 **`pnpm dev`** 时，**pnpm / npm 约定会先自动跑 `predev`，再跑 `dev`**，无需单独记一条命令。

若只想装依赖、暂不启动开发服，可手动执行：`pnpm run predev`。也可直接：`sh scripts/predev.sh`。脚本优先使用 **`python3.11`**，没有则退回到 **`python3`**。

`requirements.txt` 里**逐条写了** `g2pW`（import 名 `g2pw`）、`unicode-rbnf`、`torch` 等。若仍报 `No module named 'g2pw'`，在 `server` 目录执行 **`.venv/bin/pip install -U -r requirements.txt`**（必要时删掉 **`server/.venv`** 再 **`pnpm run predev`**）。首次安装可能较慢。

**不用 `predev`、要手写时**仍可：`cd server && python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt`，回到根目录再 `pnpm install`。

### 日常开发（一条命令）

在仓库根目录：

```bash
pnpm dev
```

会先自动执行 **`predev`**（安装 Python 与 pnpm 依赖），再同时启动 **FastAPI**（`127.0.0.1:37191`）和 **Vite**（`http://127.0.0.1:37190`，`--host --open`）。关掉终端或 `Ctrl+C` 会结束两个进程。

若依赖已装好、想**跳过 predev** 直接起服务，可用 **`pnpm run dev:api`** 与 **`pnpm run dev:web`** 各占一个终端（不要执行 `pnpm dev`，否则会先跑 `predev`）。

浏览器通过 Vite 把 `/api` 代理到 `http://127.0.0.1:37191`。页面里可选音色、输入文本；首次某音色会从 Hugging Face 下载到 **`server/voices_cache/`**，已有文件不会重复下载。

若下载报错（超时、502、或提示内容不像模型文件），常见原因是 **访问 Hugging Face 不稳定**。可在启动 uvicorn **之前**在同一终端设置环境变量 **`PIPER_VOICES_BASE_URL`**，改为你使用的镜像提供的、能与 `server/voices.json` 里各条 `onnx` / `json` 相对路径正确拼接的基址（具体域名与路径以镜像说明为准）。终端里 uvicorn 日志与页面上的错误文案（现在会解析 API 返回的 `detail`）便于对照排查。

音色列表配置在 **`server/voices.json`**。说明：**Piper 官方中文普通话 (zh_CN) 目前只有三个说话人**（华妍 / 小雅 / 超文），清单里中英条目是常见示例，需要更多声线要换其它 TTS 方案或自制模型。

### 不用网页：仅命令行合成

```bash
cd server
source .venv/bin/activate
./run '你好'
# 或
python synthesize.py --text '你好 Hello' -o /tmp/out.wav --backend python
```

默认模型路径为 **`server/models/`** 下的 `zh_CN-huayan-medium.onnx`（需自行下载一对 `.onnx` + `.onnx.json`，可选用与网页相同的 Hugging Face 链接），也可用环境变量 **`PIPER_MODEL`** 指向任意 ONNX。

官方 Piper：`https://github.com/rhasspy/piper`  
语音包索引：`https://huggingface.co/rhasspy/piper-voices`

## 概念讲解

### 第一部分：Piper 做什么

Piper 把文本先转成音素，再经 **VITS 类神经网络** 合成波形，模型以 **ONNX** 发布。听感通常 **好于系统机械音**，但在自然度、情感与长句韵律上往往 **不如参数量更大的 TTS**，这是小模型换「轻量与速度」时的常见取舍。

### 第二部分：本仓库结构

根目录的 **`src/`** 只是前端 TypeScript；**`server/`** 里的 **`synthesize.py`** 负责 CLI / 合成逻辑，**`app.py`** 提供 **`/api/voices`**、**`/api/prefetch`**、**`/api/speak`**，供页面拉列表、缓存音色、返回 WAV。

## 完整示例

根目录执行 `pnpm dev` 后，在页面选择音色并点击「生成并播放」。

## 注意事项

中英文混读限制见 **文首**。若从 Hugging Face 下载语音失败，可设环境变量 **`PIPER_VOICES_BASE_URL`**（说明见「日常开发」一小节之后）。

## 完整讲解（中文）

你从「系统自带朗读」换到 Piper，本质是 **本机跑一个小神经网络**。优点是 **依赖相对少、可完全离线（下载模型后）**；缺点是在情感、长句韵律上不如更大的模型。可以把这个仓库当作 **链路验证**：先跑通 API 与网页 → 再换英文音色对比听感；若要更高表现力，再自行调研其它 TTS 路线即可。
