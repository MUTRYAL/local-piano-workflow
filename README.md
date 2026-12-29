# Local Piano Workflow

**[简体中文](#简体中文) | [English](#english)**

---

## 简体中文

**本地 GPU 钢琴扒谱与高解析渲染工作流（零 API 费用 · 纯本地运行 · Agent-Ready）**

将任意纯钢琴视频或音频（**不仅限于 B 站，YouTube 以及所有 `yt-dlp` 支持的平台、本地音频文件都支持**）快速扒成带真实力度动态与延音踏板的 88 键真钢琴 MIDI，自动修复晚抬踏板切音后，使用 **Salamander Grand Piano V3 (48kHz / 24-bit)** 渲染出温润通透的 320 kbps MP3 成品。

单张 RTX 4070 Laptop 8GB 实测完成 **500+ 首零失败入库**，常驻显卡批处理平均 **14–20 秒/首**。

### 核心特性

- **双引擎扒谱，默认主力 `Transkun v2`（ISMIR 2024）**：原生 **`44.1 kHz`** 高解析输入 + Transformer + Neural Semi-CRF 区间级解码，**连代码带内置预训练权重仅 `50.8 MB`**（开箱即用，无需另下权重文件！）。实测同一首高密度混响钢琴曲（`Neo-Aspect` 改编版，零后处理直出对比 ByteDance 2021）：总音符 `6,094 → 3,956`、**小二度半音冲突 `991 → 84`（-91.5%）**、**高音调外鬼音 `111 → 11`（-90.1%）**。同时保留 `--engine bytedance` 作为可选备用引擎。
- **自建本地大曲库 + 按需从 MIDI 库渲染**：几十首到上千首钢琴曲都可以只存为极轻量的 MIDI 文件（500+ 首仅数 MB，远小于动辄数 GB 的 MP3），随时想听哪首再调用 `render_piano.py` 从本地 MIDI 库直接渲染出高解析 320k MP3，换新音源时也无需重新扒谱，一劳永逸。
- **多平台音源通吃**：同时支持 **B 站**（`bit.exe -D --audio-only` 国内直连）、**YouTube 及任意 `yt-dlp` 支持的视频站点**，以及**本地音频文件**（`.m4a` / `.mp3` / `.wav` / `.flac`）。
- **单进程常驻 GPU 批处理**：模型只加载一次到 CUDA，带 `state.json` 断点续跑（`batch_bili_to_midi.py`）；可选 `--render` 后台流水线并行渲染（默认关闭，GPU 扒下一首的同时 CPU 低优先级顺手渲上一首）。
  - **关闭 `--render`（默认，推荐建库）**：适合一次性批量囤几十～几百首打造轻量本地 MIDI 大曲库，最省硬盘、最不占 CPU，后续想听哪首直接从本地 MIDI 库单独渲染。
  - **开启 `--render`（适合小批直听）**：适合一次扒几首～十来首、想直接拿到 320k MP3 成品塞进播放器或发给朋友听的场景，省去跑第二遍命令的操作。
- **防晚抬踏板切音修复**：自动将落在 `note_on` 之后 `1..45 ms` 的 `CC64=0` 抬踏板事件前移到 `note_on` 之前 `20 ms`，消除闷音与卡顿感。
- **质量门禁**：自动拦截非纯钢琴 / 残缺 / 极短曲目（`notes < 300`、`pitch_range < 30st` 或 `duration < 30s`）。
- **低优先级防耳机爆音**：Windows 下自动设置 `BELOW_NORMAL`（`0x00004000`）优先级，挂机批量跑也不会拖爆 USB 耳机。
- **高解析静态峰值母带**：`sfizz_render`（`-q 2 -p 256 --use-eot`）+ 温和低频润色 + 线性峰值归一化至 `-1.2 dB`（严禁动态 `loudnorm` 避免抽吸感）。
- **Agent-Ready 一键部署**：仓库内置完整中文部署手册与可直接复制给 AI 的部署 Prompt，见 [`DEPLOY_GUIDE.md`](./DEPLOY_GUIDE.md)。

### 仓库结构

```text
local-piano-workflow/
├── README.md                    # 中英完整对等双语说明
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

### 快速开始

1. 确保电脑已安装 Python 3.10+（含 **CUDA 版 PyTorch**）和 `ffmpeg`（已加入 `PATH`）。
2. 安装轻量依赖（**不要覆盖已有 CUDA PyTorch**）：
   ```powershell
   pip install -r requirements.txt
   pip install --no-deps transkun
   ```
3. **默认 `Transkun v2` 已内置预训练权重（仅 `50.8 MB`），无需额外下载模型！**
   - 如需切换老款 ByteDance CRNN 备用引擎（`--engine bytedance`），再单独下载 164 MB 权重到 `./models/note_F1=0.9677_pedal_F1=0.9186.pth`：
     `https://hf-mirror.com/asigalov61/bytedance_piano_transcription/resolve/main/CRNN_note_F1%3D0.9677_pedal_F1%3D0.9186.pth`
4. 按需选择一套 SFZ 钢琴音源（外加 `sfizz_render.exe`）：
   - **轻量快速体验（约 73 MB，推荐新手先装）**：斯坦威音乐厅三角钢琴 [`SplendidGrandPiano`](https://github.com/sfzinstruments/SplendidGrandPiano)，一条命令即可拉取：`git clone --depth 1 https://github.com/sfzinstruments/SplendidGrandPiano.git`
   - **高解析主力进阶（约 1.2 GB，16 力度层 + 释放音/踏板声）**：`SalamanderGrandPianoV3_48khz24bit` (SFZ)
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

   # 批量任务 + 后台 CPU 并行渲染 320k MP3（可选开关，默认关闭）
   python batch_bili_to_midi.py examples/tasks.example.json state.json --render
   python batch_bili_to_midi.py examples/tasks.example.json state.json --render --render-dir ./output_mp3
   ```

### 开源协议

MIT — 第三方预训练模型权重、SFZ 采样音源与受版权保护的音乐作品仍各自遵循其原协议。

---

## English

**Local GPU Solo-Piano Audio-to-MIDI & High-Resolution SFZ Rendering Workflow (Zero API Cost · Fully Local · Agent-Ready)**

Transcribe clean solo-piano videos or audio from **Bilibili, YouTube, any `yt-dlp`-supported platform, or local audio files** into expressive 88-key MIDI files with real velocity dynamics and sustain pedal events, automatically fix late-pedal-chop artifacts, and render warm 320 kbps MP3 previews via `sfizz_render` + **Salamander Grand Piano V3 (48kHz / 24-bit)**.

Battle-tested across **500+ tracks** on a single RTX 4070 Laptop 8GB GPU (~14–20 s/song, 0 failures).

### Features

- **Dual-engine transcription, powered by `Transkun v2` (ISMIR 2024) by default**: Native **`44.1 kHz`** input with a non-hierarchical Transformer + Neural Semi-CRF interval decoder. **Only `50.8 MB` total with bundled pretrained weights**—no separate checkpoint download required! Real-world benchmark on a dense, reverberant piano cover (*Neo-Aspect* arrange, zero post-processing vs ByteDance 2021): note count `6,094 → 3,956`, **minor-2nd clashes `991 → 84` (-91.5%)**, **high-register out-of-key ghost notes `111 → 11` (-90.1%)**. The legacy ByteDance CRNN engine remains available via `--engine bytedance`.
- **Build a large local MIDI library & render on demand**: Store hundreds or thousands of solo-piano pieces as ultra-lightweight MIDI files (500+ tracks take only a few MB instead of gigabytes of MP3s). Render any track directly from your local MIDI library via `render_piano.py` whenever you want to listen—and upgrade to better SFZ soundfonts later without ever re-transcribing.
- **Multi-platform audio support**: Works with **Bilibili** (`bit.exe -D --audio-only`), **YouTube and any `yt-dlp`-supported site**, and **local audio files** (`.m4a` / `.mp3` / `.wav` / `.flac`).
- **Persistent-GPU batch processing**: Loads the ByteDance model into CUDA once and supports resumable progress tracking via `state.json` (`batch_bili_to_midi.py`); optional `--render` enables background CPU parallel rendering (off by default, renders track N at low priority while the GPU transcribes track N+1).
  - **`--render` OFF (default, best for library building)**: Ideal for batch-building a huge, disk-friendly local MIDI library (tens to hundreds of tracks) with minimal CPU load; render specific tracks from the library anytime.
  - **`--render` ON (best for small direct-play batches)**: Ideal when transcribing a handful of tracks that you want immediately as ready-to-play 320k MP3s without running a second command.
- **Anti-pedal-chop post-processing**: Automatically shifts late `CC64=0` pedal-lift events occurring `1..45 ms` after a `note_on` to `20 ms` before it, eliminating muffled chords and clicks.
- **Quality gate**: Automatically rejects non-piano, broken, or overly short tracks (`notes < 300`, `pitch_range < 30st`, or `duration < 30s`).
- **Headset-safe low priority**: Runs inference and rendering at `BELOW_NORMAL` priority on Windows (`0x00004000`) to prevent USB audio crackling during large batches.
- **High-resolution static-peak mastering**: Uses `sfizz_render` (`-q 2 -p 256 --use-eot`) with gentle low-end warmth and linear peak normalization to `-1.2 dB` (avoiding dynamic `loudnorm` pumping).
- **Agent-Ready Guide**: Includes a step-by-step setup guide and copy-paste deployment prompt for AI coding agents in [`DEPLOY_GUIDE.md`](./DEPLOY_GUIDE.md) (currently in Chinese).

### Repository Layout

```text
local-piano-workflow/
├── README.md                    # Full bilingual documentation (Chinese & English)
├── DEPLOY_GUIDE.md              # Detailed setup guide & AI Agent prompt (Chinese)
├── requirements.txt             # Lightweight deps (keep your existing CUDA PyTorch)
├── LICENSE                      # MIT
├── .gitignore
├── transcribe_piano.py          # Single-track transcription + pedal-chop fix
├── render_piano.py              # Salamander 24-bit SFZ renderer + static mastering
├── batch_bili_to_midi.py        # Persistent-GPU batch engine (Bilibili bvid + YouTube/URL)
└── examples/
    └── tasks.example.json       # Example batch manifest (Bilibili + YouTube)
```

### Quick Start

1. Ensure you have Python 3.10+ (with **CUDA-enabled PyTorch**) and `ffmpeg` available in `PATH`.
2. Install lightweight dependencies (**without overwriting your existing CUDA PyTorch**):
   ```powershell
   pip install -r requirements.txt
   pip install --no-deps transkun
   ```
3. **`Transkun v2` ships with bundled weights (`50.8 MB` total) — no extra model download needed!**
   - *(Optional)* To use the legacy ByteDance CRNN engine (`--engine bytedance`), download the 164 MB checkpoint to `./models/note_F1=0.9677_pedal_F1=0.9186.pth`:
     `https://hf-mirror.com/asigalov61/bytedance_piano_transcription/resolve/main/CRNN_note_F1%3D0.9677_pedal_F1%3D0.9186.pth`
4. Choose an SFZ piano library (plus `sfizz_render.exe`):
   - **Lightweight quick-start (~73 MB, recommended first try)**: Steinway concert grand [`SplendidGrandPiano`](https://github.com/sfzinstruments/SplendidGrandPiano) — clone in seconds: `git clone --depth 1 https://github.com/sfzinstruments/SplendidGrandPiano.git`
   - **High-resolution flagship (~1.2 GB, 16 velocity layers + release/pedal noises)**: `SalamanderGrandPianoV3_48khz24bit` (SFZ)
5. Run transcription & rendering depending on your source:
   ```powershell
   # Local audio file
   python transcribe_piano.py input.m4a output.mid
   python render_piano.py output.mid preview.mp3

   # YouTube or any yt-dlp-supported site
   yt-dlp -x --audio-format m4a -o "input.%(ext)s" "https://www.youtube.com/watch?v=VIDEO_ID"
   python transcribe_piano.py input.m4a output.mid

   # Batch mode (supports both Bilibili bvid and YouTube/generic url in tasks.json)
   python batch_bili_to_midi.py examples/tasks.example.json state.json

   # Batch mode + background CPU parallel rendering to 320k MP3 (optional, off by default)
   python batch_bili_to_midi.py examples/tasks.example.json state.json --render
   python batch_bili_to_midi.py examples/tasks.example.json state.json --render --render-dir ./output_mp3
   ```

### License

MIT — third-party pretrained model weights, SFZ sample libraries, and copyrighted music remain subject to their respective licenses.
