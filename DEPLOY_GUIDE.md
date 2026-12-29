# 本地 GPU 钢琴扒谱与高解析渲染工作流 · 一键部署手册（Agent-Ready）

> **适用对象**：想在自己的 Windows + NVIDIA GPU 电脑上，让任意 AI Agent（Antigravity / Claude Code / Codex / Cursor 等）快速搭建一套**「零 API 费用、纯本地运行、高保真真钢琴 MIDI 扒谱与渲染」**工作流的人。
>
> **实测战绩**：单张 RTX 4070 Laptop 8GB 下，单进程常驻 GPU 批处理平均 **14–20 秒/首**，累计完成 **500+ 首**零失败入库。

---

## 一、工作流总览

```text
视频/音频源（B站音频流 / YouTube / 任意 yt-dlp 支持站点 / 本地音频）
    │  bit.exe (国内直连 -D) 或 yt-dlp
    ▼
临时音频 (.m4a)
    │
    ▼
Transkun v2 (默认主力, ISMIR 2024, 原生 44.1kHz, 内置权重仅 50.8 MB)
  └─ 或 ByteDance piano_transcription_inference (--engine bytedance 备用, 164 MB)
    │
    ▼
原始 88 键 MIDI (.mid)
    │  ① 防晚抬踏板切音后处理 (fix_late_pedal_chops)
    │  ② 质量门禁 (notes >= 300, range >= 30st, dur >= 30s)
    ▼
高质量真钢琴 MIDI 曲库 (.mid)
    │  ① 全轨合并到 channel 0, program_change=0
    │  ② 复制到纯 ASCII 临时路径 (防中文/空格路径报错)
    ▼
sfizz_render.exe + Salamander Grand Piano V3 (48kHz/24-bit SFZ)
    │
    ▼
静态峰值母带 + 温和低频润色 (ffmpeg, 禁用动态 loudnorm)
    │
    ▼
320 kbps 高保真 MP3 成品
```

---

## 二、硬件与环境要求

| 项目 | 建议配置 | 说明 |
| :--- | :--- | :--- |
| 操作系统 | Windows 10 / 11 (x64) | Linux / macOS 路径与优先级参数微调即可 |
| 显卡 | NVIDIA GPU (≥ 4GB 显存) | RTX 3060 / 4060 / 4070 等均可；无独显可降级 CPU（较慢） |
| 硬盘空间 | ≥ 3 GB | 权重 ~164 MB + Salamander 24-bit ~1.2 GB + 依赖 |
| 基础工具 | Python 3.10+ (含 CUDA 版 PyTorch)、`ffmpeg` | 如已安装 ComfyUI / SD 整合包，可直接复用其内置 CUDA Python |

---

## 三、目录约定（按需修改 `BASE_DIR`）

```text
<BASE_DIR>/
├── models/
│   └── note_F1=0.9677_pedal_F1=0.9186.pth   # 164 MB ByteDance 权重
├── sfz/
│   └── SalamanderGrandPianoV3_48khz24bit/   # 24-bit 16力度层音源
│       └── SalamanderGrandPianoV3Retuned.sfz
├── tools/
│   ├── sfizz_render.exe                     # SFZ 命令行渲染器
│   └── bit.exe (或 yt-dlp.exe)              # 音频流下载工具
├── library/                                 # 归档扒好的 .mid 曲库
├── output/                                  # 渲染好的 .mp3 成品
├── transcribe_piano.py                      # 单首扒谱 + 防切音修复
├── batch_bili_to_midi.py                    # 单进程常驻 GPU 批处理
└── render_piano.py                          # Salamander 渲染 + 母带导出
```

---

## 四、一键安装步骤

### 1. 安装轻量 Python 依赖（不要覆盖已有 CUDA PyTorch）

```powershell
# 假设 PY 指向已装有 torch+cuda 的 Python
$PY = "python"  # 或 "<你的整合包>\python.exe"
& $PY -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple `
  pretty-midi pydub moduleconf six importlib_resources soxr mido soundfile
# 使用 --no-deps 安装 Transkun v2（连代码带内置权重仅 50.8 MB，不会覆盖 CUDA PyTorch）
& $PY -m pip install --no-deps transkun
```

### 2. （已免下！）默认 `Transkun v2` 内置预训练权重

- **默认主力 `Transkun v2` 权重已随 `pip install --no-deps transkun` 一起内置（`pretrained/2.0.pt`，仅 `50.8 MB`），无需再手动下载权重文件！**
- *可选备用*：如需使用老款 ByteDance CRNN 引擎（`--engine bytedance`），再单独下载 164 MB 权重到 `<BASE_DIR>\models\note_F1=0.9677_pedal_F1=0.9186.pth`：

```powershell
New-Item -ItemType Directory -Force -Path "<BASE_DIR>\models" | Out-Null
curl.exe -L -o "<BASE_DIR>\models\note_F1=0.9677_pedal_F1=0.9186.pth" `
  "https://hf-mirror.com/asigalov61/bytedance_piano_transcription/resolve/main/CRNN_note_F1%3D0.9677_pedal_F1%3D0.9186.pth"
```

### 3. 准备渲染器与音源

- **`sfizz_render.exe`**：从 [sfztools/sfizz GitHub Releases](https://github.com/sfztools/sfizz/releases) 下载 Windows x64 发行包并解压。
- **SFZ 钢琴音源（二选一，新手推荐先装轻量款！）**：
  - **轻量快速体验档（约 73 MB）**：开源斯坦威音乐厅三角钢琴 [`sfzinstruments/SplendidGrandPiano`](https://github.com/sfzinstruments/SplendidGrandPiano)，直接 `git clone --depth 1 https://github.com/sfzinstruments/SplendidGrandPiano.git` 即可十几秒开用，不用一上来下几 G 音源；使用时通过环境变量 `SALAMANDER_SFZ` 指向 `Splendid Grand Piano.sfz`。
  - **主力高解析发烧档（约 1.2 GB）**：`SalamanderGrandPianoV3_48khz24bit`（16 力度层 + 琴键释放与踏板机械噪声，动态最细腻），从 FreePats / SFZ Instruments 下载解压。
- **`ffmpeg`**：确保 `ffmpeg` 已加入系统 `PATH`（`ffmpeg -version` 有输出）。
- **音频下载器**：B 站推荐 `bit.exe`（支持 `-D --audio-only` 国内直连）；**YouTube 及其他平台**推荐 `yt-dlp`（如 `yt-dlp -x --audio-format m4a --no-playlist -o "input.%(ext)s" "<URL>"`）。

---

## 五、实战踩坑与避雷清单（必看！）

1. **PyTorch 2.6+ 权重加载报错 (`weights_only`)**
   - `piano_transcription_inference` 内部调用旧版 `torch.load`，在 PyTorch 2.6+ 会报错。
   - **解法**：在导入模型前打 4 行兼容补丁，默认设 `weights_only=False`（见下方脚本）。

2. **晚抬踏板切音 / 爆音 Bug（极隐蔽！）**
   - ByteDance 模型偶尔会把 `CC64=0`（抬踏板）放在重和弦 `note_on` 之后 `1..45 ms`，直接把刚弹响的和弦闷掉，听起来像卡顿/爆音。
   - **解法**：后处理扫描所有 `CC64 < 64` 事件，若位于某 `note_on` 之后 `1..45 ms`，将其前移到 `note_on` 之前 `20 ms`。实测可彻底消除切音。

3. **中文 / 空格 / 特殊字符路径导致 `sfizz_render.exe` 报错**
   - **解法**：渲染前把输入 `.mid` 和输出 `.wav` 暂存到纯 ASCII 路径（如 `C:\temp\_tmp.mid`），同时把所有轨道消息的 `channel` 归一到 `0`、`program_change` 归零。

4. **渲染速度与 USB 耳机爆音防护**
   - 不要用 `-q 10`（极慢且容易卡死），用 **`-q 2 -p 256 --use-eot`** 兼顾高质量与复音；
   - 在脚本启动及 `subprocess.run` 时给进程设置 **`BELOW_NORMAL_PRIORITY_CLASS` (`0x00004000`)**，即使挂机扒几百首也不会把 CPU 吃满导致 USB 声卡爆音。

5. **严禁对钢琴使用单遍动态 `loudnorm`**
   - 会造成明显的“抽吸感”（弱音被强行拉高、强音突然压瘪）。
   - **解法**：用 `ffmpeg` 的温和低频润色 EQ + 轻柔压缩 + **`volumedetect` 测峰值 → 静态线性增益到 `-1.2 dB`** → 320 kbps MP3。

6. **批量扒谱务必「单进程常驻 GPU + 断点续跑 + 质量门禁」**
   - 每首重启 Python 载入模型会白白浪费 5–10 秒；常驻进程 + JSON 状态文件可随时中断续跑；
   - 遇到非纯钢琴（如电吉他、纯鼓、极短片头）时，靠 **`notes >= 300 && range >= 30 && dur >= 30s`** 门禁自动拒掉。

7. **B 站选源铁律**
   - 搜纯钢琴独奏版时优先 `原曲还原 / 极致还原 / 钢琴谱 / Full`，避开 `乐队钢琴 / Piano Part`（多为缺少主旋律的伴奏轨）以及电吉他/教学/慢速版；
   - 高频调用搜索 API 容易触发临时限流，抓同一 UP 主曲目优先拉主页/合集列表。

8. **PowerShell 内联 Python 引号转义坑**
   - 多行 Python 脚本**不要**直接塞进 `python -c "..."`，统一写成 `.py` 文件执行。

---

## 六、三个核心脚本模板（开箱即用）

### 1. `transcribe_piano.py`（单首扒谱 + 防切音后处理）

```python
import ctypes
import os
import statistics
import subprocess
import sys
import time
import mido

BELOW_NORMAL = 0x00004000
try:
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), BELOW_NORMAL)
except Exception:
    pass

MODEL_PATH = os.environ.get("PIANO_MODEL_PATH", r"./models/note_F1=0.9677_pedal_F1=0.9186.pth")


def fix_late_pedal_chops(mid_path: str) -> dict:
    mid = mido.MidiFile(mid_path)
    tpb = mid.ticks_per_beat
    tempo = 500000
    for tr in mid.tracks:
        for msg in tr:
            if msg.type == "set_tempo":
                tempo = msg.tempo
                break

    note_on_secs = []
    for tr in mid.tracks:
        tk = 0
        for msg in tr:
            tk += msg.time
            if msg.type == "note_on" and msg.velocity > 0:
                note_on_secs.append(mido.tick2second(tk, tpb, tempo))
    note_on_secs.sort()

    shifted = 0
    clean_mid = mido.MidiFile(ticks_per_beat=tpb)
    for tr in mid.tracks:
        abs_ev = []
        tk = 0
        for msg in tr:
            tk += msg.time
            if msg.type == "end_of_track":
                continue
            sec = mido.tick2second(tk, tpb, tempo)
            if msg.type == "control_change" and msg.control == 64 and msg.value < 64:
                recent = [nt for nt in note_on_secs if 0.001 <= (sec - nt) <= 0.045]
                if recent:
                    sec = max(0.0, min(recent) - 0.020)
                    shifted += 1
            abs_ev.append((int(round(mido.second2tick(sec, tpb, tempo))), msg.copy(time=0)))
        abs_ev.sort(key=lambda x: x[0])
        ntr = mido.MidiTrack()
        last_tk = 0
        for atk, m in abs_ev:
            m.time = max(0, atk - last_tk)
            ntr.append(m)
            last_tk = atk
        ntr.append(mido.MetaMessage("end_of_track", time=0))
        clean_mid.tracks.append(ntr)

    if shifted > 0:
        clean_mid.save(mid_path)
        mid = clean_mid

    notes = [m.note for tr in mid.tracks for m in tr if m.type == "note_on" and m.velocity > 0]
    vels = [m.velocity for tr in mid.tracks for m in tr if m.type == "note_on" and m.velocity > 0]
    cc64 = sum(1 for tr in mid.tracks for m in tr if m.type == "control_change" and m.control == 64)
    if not notes:
        return {"dur": mid.length, "notes": 0, "range": 0, "cc64": cc64, "pedal_fixes": shifted}
    return {
        "dur": round(mid.length, 1),
        "notes": len(notes),
        "range": max(notes) - min(notes),
        "cc64": cc64,
        "med_vel": round(statistics.median(vels)),
        "pedal_fixes": shifted,
    }


def main():
    in_audio, out_midi = sys.argv[1], sys.argv[2]
    tmp_wav = out_midi + ".tmp16k.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", in_audio, "-ar", "16000", "-ac", "1", tmp_wav],
        capture_output=True, check=True, creationflags=BELOW_NORMAL,
    )

    import torch
    import soundfile as sf
    from piano_transcription_inference import PianoTranscription

    _orig_load = torch.load
    def _compat_load(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return _orig_load(*args, **kwargs)
    torch.load = _compat_load

    audio, sr = sf.read(tmp_wav, dtype="float32")
    t0 = time.time()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    transcriptor = PianoTranscription(device=device, checkpoint_path=MODEL_PATH)
    os.makedirs(os.path.dirname(os.path.abspath(out_midi)), exist_ok=True)
    transcriptor.transcribe(audio, out_midi)
    if os.path.exists(tmp_wav):
        os.remove(tmp_wav)

    stats = fix_late_pedal_chops(out_midi)
    print(f"DONE in {time.time()-t0:.1f}s | {stats}")


if __name__ == "__main__":
    main()
```

### 2. `render_piano.py`（Salamander 24-bit 渲染 + 静态峰值母带）

```python
import ctypes
import os
import re
import subprocess
import sys
import mido

BELOW_NORMAL = 0x00004000
try:
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), BELOW_NORMAL)
except Exception:
    pass

SFIZZ_EXE = os.environ.get("SFIZZ_EXE", r"./tools/sfizz_render.exe")
SFZ_PATH = os.environ.get("SALAMANDER_SFZ", r"./sfz/SalamanderGrandPianoV3_48khz24bit/SalamanderGrandPianoV3Retuned.sfz")
TMP_MID = os.environ.get("TMP_ASCII_MID", r"./_render_tmp.mid")
TMP_WAV = os.environ.get("TMP_ASCII_WAV", r"./_render_tmp.wav")

EQ_CHAIN = (
    "lowshelf=f=180:g=3.5,"
    "equalizer=f=95:t=q:w=1.0:g=1.5,"
    "highshelf=f=4000:g=0.8,"
    "acompressor=threshold=-18dB:ratio=1.8:attack=40:release=400:knee=6"
)


def main():
    in_midi, out_mp3 = sys.argv[1], sys.argv[2]
    mid = mido.MidiFile(in_midi)
    for tr in mid.tracks:
        for m in tr:
            if m.type == "program_change":
                m.program = 0
            if hasattr(m, "channel"):
                m.channel = 0
    mid.save(TMP_MID)

    subprocess.run(
        [SFIZZ_EXE, "--sfz", SFZ_PATH, "--midi", TMP_MID, "--wav", TMP_WAV,
         "-s", "48000", "-q", "2", "-p", "256", "--use-eot"],
        check=True, creationflags=BELOW_NORMAL,
    )

    p1 = subprocess.run(
        ["ffmpeg", "-y", "-i", TMP_WAV, "-af", f"{EQ_CHAIN},volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, creationflags=BELOW_NORMAL,
    )
    m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", p1.stderr)
    max_v = float(m_max.group(1)) if m_max else 0.0
    gain = round(-1.2 - max_v, 2)

    os.makedirs(os.path.dirname(os.path.abspath(out_mp3)), exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-i", TMP_WAV, "-af", f"{EQ_CHAIN},volume={gain}dB",
         "-c:a", "libmp3lame", "-b:a", "320k", out_mp3],
        capture_output=True, check=True, creationflags=BELOW_NORMAL,
    )
    print(f"RENDERED: {out_mp3} | max={max_v}dB gain={gain}dB | {os.path.getsize(out_mp3)/1024/1024:.2f} MB")

    for p in (TMP_MID, TMP_WAV):
        if os.path.exists(p):
            os.remove(p)


if __name__ == "__main__":
    main()
```

### 3. `batch_bili_to_midi.py`（单进程常驻 GPU 批量扒谱 + 断点续跑）

任务清单 `tasks.json` 格式（同时支持 B 站 `bvid` 和 YouTube/其他平台的 `url`）：

```json
[
  {
    "bvid": "BV1xxxxxxxxx",
    "out_midi": "./library/示例曲目_piano.mid",
    "category": "demo_bilibili",
    "title": "B站纯钢琴演奏示例"
  },
  {
    "url": "https://www.youtube.com/watch?v=VIDEO_ID",
    "id": "yt_VIDEO_ID",
    "out_midi": "./library/youtube_example.mid",
    "category": "demo_youtube",
    "title": "YouTube 纯钢琴演奏示例"
  }
]
```

核心逻辑：
1. 读取 `tasks.json` 与 `state.json`，跳过已完成且 `>= 2000 B` 的目标 MIDI 与已拒绝条目；
2. 进程启动时一次性把 ByteDance 模型加载到 CUDA；
3. 循环每首：用下载器拉音频（失败重试 2 次）→ 转 16kHz wav → 推理 → 调用 `fix_late_pedal_chops()` → 检查 `notes >= 300 && range >= 30 && dur >= 30s` 门禁 → **立刻删除临时音频** → 实时写回 `state.json`；
4. 每 20 首执行一次 `gc.collect()` 和 `torch.cuda.empty_cache()`，避免显存缓慢上涨。

---

## 七、直接发给你的 AI Agent 的一键部署 Prompt

把本文档发给你的 AI，再补下面这段话就能自动开搭：

```text
请严格按照这份文档在我的电脑上部署本地 GPU 钢琴扒谱与渲染工作流：
1. 先检查我电脑的 NVIDIA GPU、已有的 Python/CUDA PyTorch 环境、ffmpeg 和磁盘剩余空间；
2. 在我指定的目录下建立 models/ sfz/ tools/ library/ output/ 结构；
3. 不覆盖我已有的 CUDA PyTorch，安装 piano_transcription_inference 等轻量依赖；
4. 通过 hf-mirror 国内镜像下载 164 MB 钢琴扒谱权重；
5. 下载并配置 sfizz_render.exe 与 Salamander Grand Piano V3 (24-bit SFZ)；
6. 写入 transcribe_piano.py 与 render_piano.py（保留 weights_only 兼容补丁、防晚抬踏板切音后处理、BELOW_NORMAL 优先级、纯 ASCII 临时路径与静态峰值母带）；
7. 用一首短钢琴音频完成端到端扒谱 + 渲染实测，确认输出 MIDI 音符/踏板正常、MP3 可正常播放后向我汇报。
```
