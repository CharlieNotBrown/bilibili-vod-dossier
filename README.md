# Bilibili 电子杂志技能

把 B 站长视频、公开课和直播回放做成可审阅的电子杂志 PDF。技能包含全片转写、板书或幻灯片核对、封面选型、正文审校、PDF 排版和预览。公开课默认采用 Mode A 第一人称讲堂体。以多方连麦或临场弹幕回应为主的直播默认进入 Mode B 书面杂志专栏体。

## 让 AI 使用

把本仓库链接和你要处理的 B 站视频链接一起发给支持本地文件和命令的 AI：

> 请把这个仓库拉到本地，阅读根目录的 SKILL.md，先检查我电脑的运行环境。然后按技能处理我给你的 B 站视频。先让我选封面并审阅完整正文，确认后再生成 PDF。

如果你的 AI 支持安装 Agent Skills，也可以将仓库下载为文件夹 `bilibili-vod-dossier`，放进该工具的技能目录。保留 `SKILL.md`、`scripts/`、`references/` 和 `resources/` 的相对位置。

## Mode B 书面杂志专栏体

以多方连麦问答或即兴回应弹幕为主的直播，按 Mode B 分流。起草前先和用户确认采用专栏体，并约定哪些内容可以裁掉。

- 放弃按时间顺序罗列「连麦者问、主讲人答」的流水账，把问答写进 5–7 篇可独立阅读的第三人称主题专栏。
- 把直播不同时段讨论的同一个议题并拢。保留可核对的原话和可点击的时间戳，明确是谁提出了观点。
- 裁去试麦、冷场、寒暄和离题闲聊等低信息密度段落。涉及第三方而未经证实的说法，应注明是谁在直播中提出的，并说明核实情况。

## 运行环境

脚本和模板以 Windows + Python 3.12 为主要环境。下载的音视频、转写稿和导出的 PDF 建议放在单独的工作目录。

在仓库根目录安装 Python 依赖。

```bash
pip install -r requirements.txt
```

依赖清单已包含 `fonttools`、`pillow`、`markdown-it-py` 等。

- **整段转写与截图**需要 `faster-whisper`、`imageio-ffmpeg`、`numpy`、`requests`。默认用 NVIDIA CUDA，需准备兼容的 CUDA 12 cuBLAS 和 cuDNN 库（Python 发行包名为 `nvidia-cublas-cu12`、`nvidia-cudnn-cu12`）及显卡驱动。没有兼容显卡时，可在整段转写命令加 `--device cpu`。首次使用需要下载模型。
- **PDF 与逐页预览**优先使用本机 Chrome 或 Edge，也支持在 macOS、Linux 上查找常见浏览器位置。自定义浏览器路径可传 `--chrome`。没有找到浏览器时，回退到 Playwright 管理的 Chromium，首次可用 `python -m playwright install chromium` 安装。
- **生图与审校**由你的 AI 在当前工作中完成。封面、正文、目录中的实际页码和各期插图根据视频生成。`resources/lecture-journal-c3b.html` 提供排版样式，正文由 AI 在审稿后组装。

## 轻量 PDF 渲染

- **静态字重**。首次渲染使用 C3-B 模板的 HTML 时，`render_magazine_pdf.py` 会调用 `scripts/build_static_fonts.py`，从本机的思源字体和 Bahnschrift 可变字体生成静态字重，存入 `resources/fonts/`。Chromium 可将这些字体作为紧凑的 Type0 字体子集嵌入，避免 Type3 逐字描边导致的文件体积膨胀。生成的 `.ttf` 已由 `.gitignore` 排除。
- **大图优化**。默认尝试将 HTML 中引用的、达到 350 KB 的不透明本地位图缩放至长边最多 2400 px，编码为质量 88 的渐进式 JPEG。只有输出更小才在临时渲染稿中采用，原 PNG 等源文件保留原样。使用 `--no-optimize-images` 可保留原图参与渲染。

字体生成需要 `NotoSansSC-VF.ttf`、`NotoSerifSC-VF.ttf` 和 `bahnschrift.ttf`，可用 `WINDOWS_FONTS_DIR` 指定这些字体的目录。C3-B 模板另外引用 Windows 的仿宋和 Georgia 字体。macOS、Linux 或字体位置不同的环境需按本机可用字体调整对应的模板字体地址。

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
