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

SFIZZ_EXE = os.environ.get("SFIZZ_EXE", "./tools/sfizz_render.exe")
SFZ_PATH = os.environ.get("SALAMANDER_SFZ", "./sfz/SalamanderGrandPianoV3_48khz24bit/SalamanderGrandPianoV3Retuned.sfz")
TMP_MID = os.environ.get("TMP_ASCII_MID", "./_render_tmp.mid")
TMP_WAV = os.environ.get("TMP_ASCII_WAV", "./_render_tmp.wav")

EQ_CHAIN = (
    "lowshelf=f=180:g=3.5,"
    "equalizer=f=95:t=q:w=1.0:g=1.5,"
    "highshelf=f=4000:g=0.8,"
    "acompressor=threshold=-18dB:ratio=1.8:attack=40:release=400:knee=6"
)


def render_midi_to_mp3(in_midi: str, out_mp3: str, tmp_prefix: str | None = None) -> dict:
    """Render a MIDI file to 320k MP3 via sfizz_render + static-peak mastering."""
    if tmp_prefix:
        tmp_mid = f"{tmp_prefix}.mid"
        tmp_wav = f"{tmp_prefix}.wav"
    else:
        tmp_mid = TMP_MID
        tmp_wav = TMP_WAV

    try:
        mid = mido.MidiFile(in_midi)
        for tr in mid.tracks:
            for m in tr:
                if m.type == "program_change":
                    m.program = 0
                if hasattr(m, "channel"):
                    m.channel = 0
        mid.save(tmp_mid)

        subprocess.run(
            [SFIZZ_EXE, "--sfz", SFZ_PATH, "--midi", tmp_mid, "--wav", tmp_wav,
             "-s", "48000", "-q", "2", "-p", "256", "--use-eot"],
            check=True, capture_output=True, creationflags=BELOW_NORMAL,
        )

        p1 = subprocess.run(
            ["ffmpeg", "-y", "-i", tmp_wav, "-af", f"{EQ_CHAIN},volumedetect", "-f", "null", "-"],
            capture_output=True, text=True, creationflags=BELOW_NORMAL,
        )
        m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", p1.stderr)
        max_v = float(m_max.group(1)) if m_max else 0.0
        gain = round(-1.2 - max_v, 2)

        os.makedirs(os.path.dirname(os.path.abspath(out_mp3)), exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-y", "-i", tmp_wav, "-af", f"{EQ_CHAIN},volume={gain}dB",
             "-c:a", "libmp3lame", "-b:a", "320k", out_mp3],
            capture_output=True, check=True, creationflags=BELOW_NORMAL,
        )
        size_mb = round(os.path.getsize(out_mp3) / 1024 / 1024, 2)
        return {"out_mp3": out_mp3, "max_db": max_v, "gain_db": gain, "size_mb": size_mb}
    finally:
        for p in (tmp_mid, tmp_wav):
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass


def main():
    if len(sys.argv) < 3:
        print("Usage: python render_piano.py <input_midi> <output_mp3>")
        sys.exit(1)

    in_midi, out_mp3 = sys.argv[1], sys.argv[2]
    info = render_midi_to_mp3(in_midi, out_mp3)
    print(f"RENDERED: {info['out_mp3']} | max={info['max_db']}dB gain={info['gain_db']}dB | {info['size_mb']:.2f} MB")


if __name__ == "__main__":
    main()
