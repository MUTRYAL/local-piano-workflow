import argparse
import ctypes
import os
import statistics
import subprocess
import sys
import time
import types
import mido

BELOW_NORMAL = 0x00004000
try:
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), BELOW_NORMAL)
except Exception:
    pass

MODEL_PATH = os.environ.get("PIANO_MODEL_PATH", "./models/note_F1=0.9677_pedal_F1=0.9186.pth")


def audit_midi(mid_path: str, pedal_fixes: int = 0) -> dict:
    """Return basic quality statistics for a transcribed piano MIDI."""
    mid = mido.MidiFile(mid_path)
    notes = [m.note for tr in mid.tracks for m in tr if m.type == "note_on" and m.velocity > 0]
    vels = [m.velocity for tr in mid.tracks for m in tr if m.type == "note_on" and m.velocity > 0]
    cc64 = sum(1 for tr in mid.tracks for m in tr if m.type == "control_change" and m.control == 64)
    if not notes:
        return {"dur": round(mid.length, 1), "notes": 0, "range": 0, "cc64": cc64, "pedal_fixes": pedal_fixes}
    return {
        "dur": round(mid.length, 1),
        "notes": len(notes),
        "range": max(notes) - min(notes),
        "cc64": cc64,
        "med_vel": round(statistics.median(vels)),
        "uniq_vel": len(set(vels)),
        "pedal_fixes": pedal_fixes,
    }


def fix_late_pedal_chops(mid_path: str) -> dict:
    """Shift late CC64=0 (1..45ms after a note_on) to 20ms before the note_on."""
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

    return audit_midi(mid_path, pedal_fixes=shifted)


def load_transkun_model(device: str | None = None):
    """Load Transkun v2 (ISMIR 2024, bundled weights, native 44.1 kHz) without requiring pkg_resources or mir_eval."""
    import torch
    import moduleconf

    # Avoid importing optional evaluation deps (mir_eval) during pure inference
    sys.modules.setdefault("transkun.Evaluation", types.ModuleType("transkun.Evaluation"))
    import transkun

    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"

    base_dir = os.path.dirname(transkun.__file__)
    conf_path = os.path.join(base_dir, "pretrained", "2.0.conf")
    weight_path = os.path.join(base_dir, "pretrained", "2.0.pt")

    conf_mgr = moduleconf.parseFromFile(conf_path)
    TransKun = conf_mgr["Model"].module.TransKun
    conf = conf_mgr["Model"].config
    ckpt = torch.load(weight_path, map_location=device, weights_only=False)
    model = TransKun(conf=conf).to(device)
    model.load_state_dict(ckpt.get("best_state_dict", ckpt.get("state_dict")), strict=False)
    model.eval()
    return model, device


def transcribe_with_transkun(model, device: str, in_audio: str, out_midi: str) -> dict:
    """Transcribe an audio file at native 44.1 kHz using Transkun v2."""
    import torch
    import soxr
    from transkun.transcribe import readAudio
    from transkun.Data import writeMidi

    fs, audio = readAudio(in_audio)
    if fs != model.fs:
        audio = soxr.resample(audio, fs, model.fs)
    x = torch.from_numpy(audio).to(device)
    os.makedirs(os.path.dirname(os.path.abspath(out_midi)), exist_ok=True)
    with torch.no_grad():
        notes_est = model.transcribe(x, discardSecondHalf=False)
    out_mid = writeMidi(notes_est)
    out_mid.write(out_midi)
    return audit_midi(out_midi, pedal_fixes=0)


def main():
    parser = argparse.ArgumentParser(
        description="Local GPU solo-piano audio-to-MIDI transcription (Transkun v2 default, ByteDance optional)."
    )
    parser.add_argument("input_audio", help="Input audio file (.m4a/.mp3/.wav/.flac)")
    parser.add_argument("output_midi", help="Output MIDI file path")
    parser.add_argument(
        "--engine",
        choices=["transkun", "bytedance"],
        default="transkun",
        help="Transcription engine: transkun (default, 44.1kHz Transformer+Semi-CRF) or bytedance (legacy 16kHz CRNN)",
    )
    args = parser.parse_args()

    in_audio, out_midi = args.input_audio, args.output_midi
    t0 = time.time()

    if args.engine == "transkun":
        model, device = load_transkun_model()
        stats = transcribe_with_transkun(model, device, in_audio, out_midi)
        print(f"DONE [transkun] in {time.time()-t0:.1f}s | {stats}")
        return

    tmp_wav = out_midi + ".tmp16k.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", in_audio, "-ar", "16000", "-ac", "1", tmp_wav],
        capture_output=True, check=True, creationflags=BELOW_NORMAL,
    )

    import torch
    import soundfile as sf
    from piano_transcription_inference import PianoTranscription

    # PyTorch 2.6+ compatibility patch
    _orig_load = torch.load
    def _compat_load(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return _orig_load(*args, **kwargs)
    torch.load = _compat_load

    audio, _ = sf.read(tmp_wav, dtype="float32")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    transcriptor = PianoTranscription(device=device, checkpoint_path=MODEL_PATH)
    os.makedirs(os.path.dirname(os.path.abspath(out_midi)), exist_ok=True)
    transcriptor.transcribe(audio, out_midi)

    if os.path.exists(tmp_wav):
        os.remove(tmp_wav)

    stats = fix_late_pedal_chops(out_midi)
    print(f"DONE [bytedance] in {time.time()-t0:.1f}s | {stats}")


if __name__ == "__main__":
    main()
