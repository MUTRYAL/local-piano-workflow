import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes
import gc
import glob
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from transcribe_piano import fix_late_pedal_chops, load_transkun_model, transcribe_with_transkun

BELOW_NORMAL = 0x00004000
try:
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), BELOW_NORMAL)
except Exception:
    pass

BIT_EXE = os.environ.get("BIT_EXE", "./tools/bit.exe")
YTDLP_EXE = os.environ.get("YTDLP_EXE", "yt-dlp")
MODEL_PATH = os.environ.get("PIANO_MODEL_PATH", "./models/note_F1=0.9677_pedal_F1=0.9186.pth")
TMP_DIR = os.environ.get("TMP_AUDIO_DIR", "./tmp_audio")
os.makedirs(TMP_DIR, exist_ok=True)


def task_key(t: dict) -> str:
    if t.get("id"):
        return str(t["id"])
    if t.get("bvid"):
        return str(t["bvid"])
    if t.get("url"):
        h = hashlib.md5(t["url"].encode("utf-8")).hexdigest()[:12]
        return f"url_{h}"
    raise ValueError(f"Task missing id/bvid/url: {t}")


def load_state(state_path: str) -> dict:
    if os.path.exists(state_path):
        try:
            with open(state_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"done": {}, "rejected": {}, "failed": {}}


def save_state(state_path: str, state: dict) -> None:
    tmp = state_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, state_path)


def download_audio(t: dict, key: str) -> str:
    """Download audio-only from Bilibili (via bit.exe) or YouTube/other sites (via yt-dlp)."""
    for old in glob.glob(os.path.join(TMP_DIR, f"*{key}*")):
        try:
            os.remove(old)
        except Exception:
            pass

    if t.get("bvid"):
        bvid = t["bvid"]
        cmd = [BIT_EXE, "video", "download", bvid, "-D", "--audio-only", "-o", TMP_DIR]
        pattern = os.path.join(TMP_DIR, f"*{bvid}*")
    elif t.get("url"):
        url = t["url"]
        out_tpl = os.path.join(TMP_DIR, f"{key}.%(ext)s")
        cmd = [YTDLP_EXE, "-x", "--audio-format", "m4a", "--no-playlist", "-o", out_tpl, url]
        pattern = os.path.join(TMP_DIR, f"{key}.*")
    else:
        raise RuntimeError(f"Task {key} has neither bvid nor url")

    for attempt in range(3):
        p = subprocess.run(
            cmd,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=BELOW_NORMAL, timeout=240,
        )
        matches = [m for m in glob.glob(pattern) if not m.endswith((".part", ".ytdl"))]
        if p.returncode == 0 and matches:
            return matches[0]
        if attempt < 2:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Download failed for {key}")


def resolve_out_mp3(t: dict, out_midi: str, render_dir: str | None) -> str:
    if t.get("out_mp3"):
        return t["out_mp3"]
    base_name = os.path.splitext(os.path.basename(out_midi))[0] + ".mp3"
    if render_dir:
        return os.path.join(render_dir, base_name)
    return os.path.join(os.path.dirname(os.path.abspath(out_midi)), base_name)


def main():
    parser = argparse.ArgumentParser(
        description="Persistent-GPU batch piano transcription (Bilibili bvid + YouTube/generic url) with optional parallel SFZ rendering."
    )
    parser.add_argument("tasks_json", help="Path to tasks.json manifest")
    parser.add_argument("state_json", help="Path to resumable state.json file")
    parser.add_argument("limit", nargs="?", type=int, default=0, help="Optional max number of pending tracks to process")
    parser.add_argument("--render", action="store_true", help="Enable background CPU parallel rendering to 320k MP3 (default: off)")
    parser.add_argument("--render-dir", default=None, help="Optional output directory for rendered MP3 files (defaults to alongside each MIDI)")
    parser.add_argument(
        "--engine",
        choices=["transkun", "bytedance"],
        default="transkun",
        help="Transcription engine: transkun (default, 44.1kHz Transformer+Semi-CRF) or bytedance (legacy 16kHz CRNN)",
    )
    args = parser.parse_args()

    tasks_path, state_path, limit = args.tasks_json, args.state_json, args.limit
    enable_render, render_dir, engine = args.render, args.render_dir, args.engine

    with open(tasks_path, "r", encoding="utf-8") as f:
        tasks = json.load(f)

    state = load_state(state_path)
    state_lock = threading.Lock()
    pending = []
    for t in tasks:
        key = task_key(t)
        out_midi = t["out_midi"]
        if key in state["done"] and os.path.exists(out_midi) and os.path.getsize(out_midi) >= 2000:
            continue
        if key in state["rejected"]:
            continue
        if os.path.exists(out_midi) and os.path.getsize(out_midi) >= 2000:
            state["done"][key] = {"out_midi": out_midi, "title": t.get("title", ""), "category": t.get("category", "")}
            continue
        pending.append((key, t))

    save_state(state_path, state)
    if limit > 0:
        pending = pending[:limit]

    print(
        f"BATCH START | engine={engine} | total={len(tasks)} | pending={len(pending)} | done={len(state['done'])} | render={enable_render}",
        flush=True,
    )
    if not pending:
        return

    render_fn = None
    render_pool = None
    render_stats = {"ok": 0, "fail": 0}
    if enable_render:
        from render_piano import render_midi_to_mp3 as render_fn
        render_pool = ThreadPoolExecutor(max_workers=1)

    def _bg_render(k: str, midi_path: str, mp3_path: str):
        t_r = time.time()
        tmp_prefix = os.path.join(TMP_DIR, f"_r_{k}")
        try:
            info = render_fn(midi_path, mp3_path, tmp_prefix=tmp_prefix)
            with state_lock:
                if k in state["done"]:
                    state["done"][k]["out_mp3"] = mp3_path
                    state["done"][k].pop("render_error", None)
                save_state(state_path, state)
                render_stats["ok"] += 1
            print(f"[RENDER OK] {k} ({time.time()-t_r:.1f}s) {info['size_mb']:.2f} MB | {os.path.basename(mp3_path)}", flush=True)
        except Exception as re_err:
            with state_lock:
                if k in state["done"]:
                    state["done"][k]["render_error"] = str(re_err)[:200]
                save_state(state_path, state)
                render_stats["fail"] += 1
            print(f"[RENDER FAIL] {k}: {str(re_err)[:120]}", flush=True)

    import torch
    tk_model = None
    tk_device = None
    transcriptor = None
    sf = None
    if engine == "transkun":
        tk_model, tk_device = load_transkun_model()
    else:
        import soundfile as sf
        from piano_transcription_inference import PianoTranscription

        _orig_load = torch.load
        def _compat_load(*args, **kwargs):
            kwargs.setdefault("weights_only", False)
            return _orig_load(*args, **kwargs)
        torch.load = _compat_load

        device = "cuda" if torch.cuda.is_available() else "cpu"
        transcriptor = PianoTranscription(device=device, checkpoint_path=MODEL_PATH)

    ok_cnt = rej_cnt = fail_cnt = 0
    t_batch = time.time()

    try:
        for idx, (key, t) in enumerate(pending, 1):
            out_midi = t["out_midi"]
            title, cat = t.get("title", ""), t.get("category", "")
            in_audio = None
            tmp_wav = os.path.join(TMP_DIR, f"_{key}_16k.wav")
            t0 = time.time()
            try:
                in_audio = download_audio(t, key)
                if engine == "transkun":
                    os.makedirs(os.path.dirname(os.path.abspath(out_midi)), exist_ok=True)
                    stats = transcribe_with_transkun(tk_model, tk_device, in_audio, out_midi)
                else:
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", in_audio, "-ar", "16000", "-ac", "1", tmp_wav],
                        capture_output=True, check=True, creationflags=BELOW_NORMAL,
                    )
                    audio, sr = sf.read(tmp_wav, dtype="float32")
                    dur_audio = len(audio) / float(sr)
                    if dur_audio < 25:
                        with state_lock:
                            state["rejected"][key] = {"reason": f"too_short({dur_audio:.1f}s)", "title": title, "category": cat}
                        rej_cnt += 1
                        continue
                    os.makedirs(os.path.dirname(os.path.abspath(out_midi)), exist_ok=True)
                    old_stdout = sys.stdout
                    sys.stdout = open(os.devnull, "w")
                    try:
                        transcriptor.transcribe(audio, out_midi)
                    finally:
                        sys.stdout.close()
                        sys.stdout = old_stdout
                    stats = fix_late_pedal_chops(out_midi)

                if stats["notes"] < 300 or stats["range"] < 30 or stats["dur"] < 30:
                    if os.path.exists(out_midi):
                        os.remove(out_midi)
                    with state_lock:
                        state["rejected"][key] = {"reason": "low_quality", "stats": stats, "title": title, "category": cat}
                    rej_cnt += 1
                    print(f"[{idx}/{len(pending)}] REJECT {key} | {stats}", flush=True)
                else:
                    with state_lock:
                        state["done"][key] = {"out_midi": out_midi, "stats": stats, "engine": engine, "title": title, "category": cat}
                    ok_cnt += 1
                    print(f"[{idx}/{len(pending)}] OK {key} ({time.time()-t0:.1f}s) | {os.path.basename(out_midi)}", flush=True)
                    if render_pool is not None:
                        out_mp3 = resolve_out_mp3(t, out_midi, render_dir)
                        render_pool.submit(_bg_render, key, out_midi, out_mp3)
            except Exception as e:
                with state_lock:
                    state["failed"][key] = {"error": str(e)[:200], "title": title, "category": cat}
                fail_cnt += 1
                print(f"[{idx}/{len(pending)}] FAIL {key}: {str(e)[:120]}", flush=True)
            finally:
                for p in (in_audio, tmp_wav):
                    if p and os.path.exists(p):
                        try:
                            os.remove(p)
                        except Exception:
                            pass
                with state_lock:
                    save_state(state_path, state)

            if idx % 20 == 0:
                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            time.sleep(1.2)
    finally:
        if render_pool is not None:
            print("Waiting for background render queue to finish...", flush=True)
            render_pool.shutdown(wait=True)

    render_msg = f" | rendered={render_stats['ok']} render_fail={render_stats['fail']}" if enable_render else ""
    print(f"BATCH DONE | ok={ok_cnt} rej={rej_cnt} fail={fail_cnt}{render_msg} | elapsed={(time.time()-t_batch)/60:.1f}m", flush=True)


if __name__ == "__main__":
    main()
