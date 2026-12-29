# Local Piano Pipeline

**Local GPU Solo-Piano Audio-to-MIDI & High-Resolution SFZ Rendering Pipeline (Agent-Ready)**

A zero-API-cost, fully local workflow for transcribing clean solo-piano videos/audio into expressive 88-key MIDI files (with real velocity dynamics and sustain pedal events) using ByteDance `piano_transcription_inference` on CUDA, fixing common pedal-chop artifacts automatically, and rendering warm 320 kbps MP3 previews via `sfizz_render` + Salamander Grand Piano V3 (48kHz / 24-bit).

Battle-tested across **500+ tracks** on a single RTX 4070 Laptop 8GB GPU (~14–20 s/song, 0 failures).

## Features

- **Fast local GPU transcription**: Single-process persistent CUDA batch engine (`batch_bili_to_midi.py`) with resume-from-checkpoint state tracking.
- **Anti-pedal-chop post-processing**: Automatically shifts late `CC64=0` pedal-lift events occurring `1..45 ms` after a `note_on` to `20 ms` before it, eliminating muffled chords and clicks.
- **Quality gate**: Automatically rejects non-piano/short/broken tracks (`notes < 300`, `pitch_range < 30st`, or `duration < 30s`).
- **Headset-safe low priority**: Runs heavy inference/rendering at `BELOW_NORMAL` priority on Windows (`0x00004000`) to avoid USB audio crackling.
- **High-resolution static-peak mastering**: Renders via `sfizz_render` (`-q 2 -p 256 --use-eot`) and applies gentle low-end warmth + linear peak normalization to `-1.2 dB` (no dynamic `loudnorm` pumping).
- **Agent-Ready Guide**: See [`DEPLOY_GUIDE.md`](./DEPLOY_GUIDE.md) for a step-by-step setup guide and copy-paste deployment prompt for AI coding agents.

## Repository Layout

```text
local-piano-pipeline/
├── README.md
├── DEPLOY_GUIDE.md              # Step-by-step guide & Agent deployment prompt
├── requirements.txt             # Lightweight deps (keep your existing CUDA PyTorch)
├── LICENSE                      # MIT
├── .gitignore
├── transcribe_piano.py          # Single-track transcription + pedal-chop fix
├── render_piano.py              # Salamander 24-bit SFZ renderer + static mastering
├── batch_bili_to_midi.py        # Persistent-GPU batch pipeline with resume
└── examples/
    └── tasks.example.json       # Example batch task manifest
```

## Quick Start

1. Ensure you have Python 3.10+ with **CUDA-enabled PyTorch** and `ffmpeg` in `PATH`.
2. Install lightweight dependencies (without overwriting your CUDA PyTorch):
   ```powershell
   pip install -r requirements.txt
   ```
3. Download the ByteDance checkpoint (~164 MB) to `./models/note_F1=0.9677_pedal_F1=0.9186.pth`:
   - Mirror (China-friendly): `https://hf-mirror.com/asigalov61/bytedance_piano_transcription/resolve/main/CRNN_note_F1%3D0.9677_pedal_F1%3D0.9186.pth`
4. Download `sfizz_render.exe` and `SalamanderGrandPianoV3_48khz24bit` (SFZ).
5. Transcribe & render:
   ```powershell
   python transcribe_piano.py input.m4a output.mid
   python render_piano.py output.mid preview.mp3
   ```

## License

MIT — note that third-party pretrained model weights, SFZ sample libraries, and copyrighted music remain subject to their respective licenses.
