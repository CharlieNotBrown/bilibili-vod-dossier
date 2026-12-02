# Bilibili 电子杂志技能

把 B 站长视频、公开课和直播回放做成可审阅的电子杂志 PDF。技能包含全片转写、板书或幻灯片核对、封面选型、正文审校、PDF 排版和预览。公开课默认用第一人称讲堂体，多人连麦可用第三人称专题杂志体。

## 让 AI 使用

把本仓库链接和你要处理的 B 站视频链接一起发给支持本地文件和命令的 AI：

> 请把这个仓库拉到本地，阅读根目录的 SKILL.md，先检查我电脑的运行环境。然后按技能处理我给你的 B 站视频。先让我选封面并审阅完整正文，确认后再生成 PDF。

如果你的 AI 支持安装 Agent Skills，也可以将仓库下载为文件夹 `bilibili-vod-dossier`，放进该工具的技能目录。保留 `SKILL.md`、`scripts/`、`references/` 和 `resources/` 的相对位置。

## 运行环境

脚本和模板按 Windows + Python 3.12 编写。请在单独的工作目录中保存下载的音视频、转写稿和导出的 PDF。

- **整段转写与截图**需要 `faster-whisper`、`imageio-ffmpeg`、`numpy`、`requests`。默认用 NVIDIA CUDA，需准备兼容的 CUDA 12 cuBLAS 和 cuDNN 库（Python 发行包名为 `nvidia-cublas-cu12`、`nvidia-cudnn-cu12`）及显卡驱动。没有兼容显卡时，可在整段转写命令加 `--device cpu`。首次使用需要下载模型。
- **PDF 与逐页预览**需要 `playwright`、`pypdf`、`pymupdf` 和 Chrome 或 Edge。浏览器位于自定义位置时可传 `--chrome`。模板会读取 Windows 字体目录里的字体，使用前请确认 Noto Sans SC、Noto Serif SC 等字体可用，或按本机情况调整模板的字体路径。
- **生图与审校**由你的 AI 在当前工作中完成。封面、正文、目录中的实际页码和各期插图根据视频生成。`resources/lecture-journal-c3b.html` 提供排版样式，正文由 AI 在审稿后组装。

## 可选的 Qwen 片段复听辅助

仅遇到专名、术语等难辨片段时使用。它需要单独准备 [audio.cpp Windows CUDA 版](https://github.com/0xShug0/audio.cpp/releases/tag/v0.9.6)、兼容的 CUDA 运行库、[Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B)、[Qwen3-ForcedAligner-0.6B](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B) 及 audio.cpp 兼容的 [Silero VAD 权重](https://github.com/0xShug0/audio.cpp/blob/v0.9.6/assets/framework/models/silero_vad/silero_vad_16k.safetensors)。将软件与模型放在任意目录，使用 `--runtime` 指向该目录。

```text
<qwen_runtime_dir>/
├── audio-cpp/                       # audiocpp_cli.exe 和所需 DLL
└── models/
    ├── Qwen3-ASR-1.7B-hf/            # Hugging Face 模型文件
    ├── Qwen3-ForcedAligner-0.6B/     # Hugging Face 模型文件
    └── silero_vad/
        └── silero_vad_16k.safetensors
```

Qwen 输出时间戳对应原视频，JSON 只记源文件名。也可以直接听原声并在稿件标注有疑义的说法。模型权重和运行库由使用者在本机准备。
