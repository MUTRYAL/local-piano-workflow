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

MODEL_PATH = os.environ.get("PIANO_MODEL_PATH", "./models/note_F1=0.9677_pedal_F1=0.9186.pth")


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
        mid = clean_mid

    notes = [m.note for tr in mid.tracks for m in tr if m.type == "note_on" and m.velocity > 0]
    vels = [m.velocity for tr in mid.tracks for m in tr if m.type == "note_on" and m.velocity > 0]
    cc64 = sum(1 for tr in mid.tracks for m in tr if m.type == "control_change" and m.control == 64)
    if not notes:
        return {"dur": round(mid.length, 1), "notes": 0, "range": 0, "cc64": cc64, "pedal_fixes": shifted}
    return {
        "dur": round(mid.length, 1),
        "notes": len(notes),
        "range": max(notes) - min(notes),
        "cc64": cc64,
        "med_vel": round(statistics.median(vels)),
        "uniq_vel": len(set(vels)),
        "pedal_fixes": shifted,
    }


def main():
    if len(sys.argv) < 3:
        print("Usage: python transcribe_piano.py <input_audio> <output_midi>")
        sys.exit(1)

    in_audio, out_midi = sys.argv[1], sys.argv[2]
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
