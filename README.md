# Local Piano Pipeline（本地 GPU 钢琴扒谱与高解析渲染管线）

**零 API 费用、纯本地运行、开箱即用（Agent-Ready）**——把任意纯钢琴视频或音频（**不仅限于 B 站，YouTube 以及所有 `yt-dlp` 支持的平台、本地音频文件都支持**）快速扒成带真实力度动态与延音踏板的 88 键真钢琴 MIDI，并自动修复晚抬踏板切音后，用 **Salamander Grand Piano V3 (48kHz / 24-bit)** 渲染出温润通透的 320 kbps MP3 成品。

单张 RTX 4070 Laptop 8GB 实测完成 **500+ 首零失败入库**，常驻显卡批处理平均 **14–20 秒/首**。

## ✨ 核心特性

- **多平台音源通吃**：同时支持 **B 站**（`bit.exe -D --audio-only` 国内直连）、**YouTube 及任意 `yt-dlp` 支持的视频站点**，以及**本地音频文件**（`.m4a` / `.mp3` / `.wav` / `.flac`）。
- **单进程常驻 GPU 批处理**：模型只加载一次到 CUDA，带 `state.json` 断点续跑（`batch_bili_to_midi.py`）。
- **防晚抬踏板切音修复**：自动将落在 `note_on` 之后 `1..45 ms` 的 `CC64=0` 抬踏板事件前移到 `note_on` 之前 `20 ms`，消除闷音与卡顿感。
- **质量门禁**：自动拦截非纯钢琴 / 残缺 / 极短曲目（`notes < 300`、`pitch_range < 30st` 或 `duration < 30s`）。
- **低优先级防耳机爆音**：Windows 下自动设置 `BELOW_NORMAL`（`0x00004000`）优先级，挂机批量跑也不会拖爆 USB 耳机。
- **高解析静态峰值母带**：`sfizz_render`（`-q 2 -p 256 --use-eot`）+ 温和低频润色 + 线性峰值归一化至 `-1.2 dB`（严禁动态 `loudnorm` 避免抽吸感）。
- **Agent-Ready 一键部署**：仓库内置完整中文部署手册与可直接复制给 AI 的部署 Prompt，见 [`DEPLOY_GUIDE.md`](./DEPLOY_GUIDE.md)。

## 📁 仓库结构

```text
local-piano-pipeline/
├── README.md                    # 中文为主 + 英文摘要
├── DEPLOY_GUIDE.md              # 详细中文部署手册 & AI Agent 一键部署 Prompt
├── requirements.txt             # 轻量依赖（不覆盖已有 CUDA PyTorch）
├── LICENSE                      # MIT
├── .gitignore
├── transcribe_piano.py          # 单首扒谱 + 防晚抬踏板切音修复
├── render_piano.py              # Salamander 24-bit 渲染 + 静态峰值母带
├── batch_bili_to_midi.py        # 支持 B 站 bvid 与 YouTube/通用 url 的常驻 GPU 批处理
└── examples/
    └── tasks.example.json       # B 站 + YouTube 批量任务清单示例
```

## 🚀 快速开始

1. 确保电脑已安装 Python 3.10+（含 **CUDA 版 PyTorch**）和 `ffmpeg`（已加入 `PATH`）。
2. 安装轻量依赖（不要覆盖已有 CUDA PyTorch）：
   ```powershell
   pip install -r requirements.txt
   ```
3. 下载 ByteDance 钢琴扒谱权重（~164 MB）到 `./models/note_F1=0.9677_pedal_F1=0.9186.pth`：
   - 国内镜像：`https://hf-mirror.com/asigalov61/bytedance_piano_transcription/resolve/main/CRNN_note_F1%3D0.9677_pedal_F1%3D0.9186.pth`
4. 下载 `sfizz_render.exe` 与 `SalamanderGrandPianoV3_48khz24bit` (SFZ)。
5. 按音源选择对应命令：
   ```powershell
   # 本地音频直接扒谱 + 渲染
   python transcribe_piano.py input.m4a output.mid
   python render_piano.py output.mid preview.mp3

   # YouTube 或任意 yt-dlp 平台单首下载后扒谱
   yt-dlp -x --audio-format m4a -o "input.%(ext)s" "https://www.youtube.com/watch?v=VIDEO_ID"
   python transcribe_piano.py input.m4a output.mid

   # 批量任务（tasks.json 中同时支持 B 站 bvid 和 YouTube/其他平台 url）
   python batch_bili_to_midi.py examples/tasks.example.json state.json
   ```

---

## English Overview

**Local Piano Pipeline** is a zero-API-cost, fully local GPU workflow for transcribing clean solo-piano audio/videos from **Bilibili, YouTube, any `yt-dlp`-supported site, or local audio files** into expressive 88-key MIDI files with real velocities and sustain pedals (via ByteDance `piano_transcription_inference`), fixing late-pedal-chop artifacts automatically, and rendering warm 320 kbps MP3 previews via `sfizz_render` + **Salamander Grand Piano V3 (48kHz / 24-bit)**.

Battle-tested across **500+ tracks** on an RTX 4070 Laptop 8GB GPU (~14–20 s/song, 0 failures).

- Supports both `bvid` (Bilibili via `bit.exe -D --audio-only`) and `url` (YouTube / any site via `yt-dlp`) in `batch_bili_to_midi.py`.
- Full Chinese deployment guide and copy-paste AI Agent prompt: [`DEPLOY_GUIDE.md`](./DEPLOY_GUIDE.md).

## License

MIT — third-party pretrained model weights, SFZ sample libraries, and copyrighted music remain subject to their respective licenses.
