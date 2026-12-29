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


def main():
    if len(sys.argv) < 3:
        print("Usage: python render_piano.py <input_midi> <output_mp3>")
        sys.exit(1)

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
