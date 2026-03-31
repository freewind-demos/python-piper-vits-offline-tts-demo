# Piper 离线 TTS（VITS / ONNX）

## 简介

这个 Demo 演示如何用 **Piper** 在本机把中英文字转成 `.wav`。Piper 是 **很小的 ONNX 模型 + 独立可执行文件**，不依赖 PyTorch，适合做「第一步跑通离线合成」。

## 快速开始

### 环境要求

已安装 **Python 3.10+**（只做脚本调用；真正推理在 `piper` 二进制里）。

需要准备两样东西：

1. **piper 可执行文件**（macOS 从 GitHub Release 下载对应架构压缩包，解压后把 `piper` 放进 PATH，或设置环境变量 `PIPER_BINARY`）。
2. **中文语音模型**（`.onnx` 和同名的 `.onnx.json`，放在本仓库的 `models/` 下，或通过 `PIPER_MODEL` 指向绝对路径）。

官方仓库：`https://github.com/rhasspy/piper`

语音模型索引：`https://huggingface.co/rhasspy/piper-voices`

### 下载 Piper（macOS 示例）

到 `https://github.com/rhasspy/piper/releases` 下载与你的 CPU 架构一致的压缩包，例如 Apple Silicon 常见为 `piper_macos_aarch64.tar.gz`。解压后得到 `piper`，可以：

```bash
sudo mv piper /usr/local/bin/
```

或任意目录并导出：

```bash
export PIPER_BINARY="$HOME/bin/piper"
```

### 下载中文语音（示例：中等体量 huayan）

在仓库根目录执行（会写入 `models/`）：

```bash
cd models
curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/zh/zh_CN/huayan/medium/zh_CN-huayan-medium.onnx
curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/zh/zh_CN/huayan/medium/zh_CN-huayan-medium.onnx.json
cd ..
```

若要读英文为主，可在 `piper-voices` 里另选一个 `en_US` 等模型，并把脚本默认路径或 `PIPER_MODEL` 改成对应 `.onnx`。

### 运行

```bash
cd python-piper-vits-offline-tts-demo

python3 src/synthesize.py --text '你好 Hello' -o /tmp/piper-out.wav
```

使用环境变量指定二进制与模型（可选）：

```bash
export PIPER_BINARY=/path/to/piper
export PIPER_MODEL=/path/to/zh_CN-huayan-medium.onnx
python3 src/synthesize.py -o /tmp/out.wav
```

## 概念讲解

### 第一部分：Piper 做什么

Piper 把文本先转成音素，再经 **VITS 类神经网络** 合成波形，模型以 **ONNX** 发布，所以用一个很小的 `piper` 宿主程序就能离线跑，不用装 PyTorch。代价是：听感通常 **好于系统机械音**，但一般 **不如** 后面 MeloTTS / ChatTTS 那种大模型细腻。

### 第二部分：本脚本在干什么

`src/synthesize.py` 只做三件事：找到 `piper`、检查 `.onnx` 与 `.onnx.json` 是否存在、把 `--text` 用 UTF-8 交给 `piper` 的标准输入并写出 `--output`。这样 Demo 保持最短，方便你换成别的语言包或接到自己的项目里。

## 完整示例

合成默认示例句到当前目录：

```bash
python3 src/synthesize.py -o demo.wav
```

## 注意事项

Piper 一次只能用一个语音模型；**中英混读**时如果你选的是中文模型，英文单词往往带中文口音，这是正常现象。需要更自然的混读，请试 MeloTTS（中英混合）或 ChatTTS Demo。

若 `curl` 下载 Hugging Face 较慢，可用浏览器打开同一链接另存为，再放进 `models/`。

## 完整讲解（中文）

你从「系统自带朗读」换到 Piper，本质是换成 **本机跑一个小神经网络**，而不是操作系统内置规则。Piper 的优点是 **依赖少、速度快、完全离线**，适合本地助手、离线播报、嵌入式场景。缺点是在情感、长句韵律上不如更大的模型。建议你把本 Demo 当作 **链路验证**：下载模型 → 生成 wav → 再换英文模型对比听感。跑通后再打开 `python-melotts-fast-multilingual-tts-demo` 做第二步。
