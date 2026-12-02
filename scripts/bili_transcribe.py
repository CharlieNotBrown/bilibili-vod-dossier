"""Download Bilibili DASH audio and transcribe locally via RTX GPU faster-whisper."""

import argparse
import glob
import os
import re
import site
import subprocess
import sys
import time
import wave
from pathlib import Path

# Inject Windows NVIDIA CUDA 12 DLL directories before importing ctranslate2 / faster_whisper.
for _sp in site.getsitepackages() + [site.getusersitepackages()]:
    if _sp and os.path.isdir(_sp):
        for _bin_dir in glob.glob(os.path.join(_sp, "nvidia", "*", "bin")):
            if os.path.isdir(_bin_dir):
                os.add_dll_directory(_bin_dir)
                os.environ["PATH"] = _bin_dir + os.pathsep + os.environ.get("PATH", "")

import imageio_ffmpeg
import numpy as np
import requests
from faster_whisper import WhisperModel


def extract_bvid(url_or_bvid: str) -> str:
    """Extract a BV ID from a Bilibili URL or return a bare BV string."""
    match = re.search(r"(BV[0-9A-Za-z]+)", url_or_bvid)
    if not match:
        raise ValueError(f"Could not find a valid BV ID in: {url_or_bvid}")
    return match.group(1)


def fmt_ts(sec: float) -> str:
    """Format seconds as HH:MM:SS."""
    sec = max(0, int(sec))
    return f"{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"


def build_headers(bvid: str) -> dict:
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": f"https://www.bilibili.com/video/{bvid}",
    }


def fetch_video_info(bvid: str, headers: dict) -> dict:
    """Fetch Bilibili view API metadata for the given BV ID."""
    url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
    resp = requests.get(url, headers=headers, timeout=20).json()
    if resp.get("code") != 0 or not resp.get("data"):
        raise RuntimeError(f"Bilibili view API error: {resp}")
    return resp["data"]


def select_parts(pages: list[dict], part_arg: str) -> list[dict]:
    """Select target pages from `--part` ('1', '1,2', or 'all')."""
    if part_arg.strip().lower() == "all":
        return pages
    wanted = {int(x.strip()) for x in part_arg.split(",") if x.strip()}
    selected = [p for p in pages if p.get("page") in wanted]
    if not selected:
        available = [p.get("page") for p in pages]
        raise ValueError(f"Requested parts {wanted} not found; available={available}")
    return selected


def download_dash_audio(bvid: str, cid: int, m4s_path: Path, headers: dict, audio_id: int) -> None:
    """Download the target DASH audio track (defaults to lowest bandwidth / 30216)."""
    if m4s_path.exists() and m4s_path.stat().st_size > 1024 * 1024:
        print(f"[SKIP] Audio exists: {m4s_path} ({m4s_path.stat().st_size} bytes)", flush=True)
        return

    api_url = f"https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&fnval=16"
    resp = requests.get(api_url, headers=headers, timeout=20).json()
    if resp.get("code") != 0:
        raise RuntimeError(f"Bilibili playurl API error: {resp}")

    audios = resp.get("data", {}).get("dash", {}).get("audio", [])
    if not audios:
        raise RuntimeError("No DASH audio tracks found in playurl response")

    target = next((a for a in audios if a.get("id") == audio_id), None)
    if target is None:
        target = sorted(audios, key=lambda x: x.get("bandwidth", 10**9))[0]

    urls = [u for u in ([target.get("baseUrl")] + (target.get("backupUrl") or [])) if u]
    print(f"[DOWNLOAD] cid={cid} audio_id={target.get('id')} bandwidth={target.get('bandwidth')}", flush=True)

    last_err = None
    for idx, url in enumerate(urls):
        try:
            with requests.get(url, headers=headers, stream=True, timeout=30) as r:
                r.raise_for_status()
                expected = int(r.headers.get("Content-Length", 0))
                written = 0
                with open(m4s_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 256):
                        if chunk:
                            f.write(chunk)
                            written += len(chunk)
                print(f"[DOWNLOAD] Saved {written} bytes (expected {expected})", flush=True)
                if m4s_path.stat().st_size > 100 * 1024:
                    return
        except Exception as exc:
            last_err = exc
            print(f"[DOWNLOAD] URL #{idx} failed: {exc}", flush=True)

    raise RuntimeError(f"All audio download URLs failed: {last_err}")


def convert_to_16k_wav(m4s_path: Path, wav_path: Path) -> None:
    """Convert downloaded DASH audio into 16kHz mono 16-bit PCM WAV via imageio_ffmpeg."""
    if wav_path.exists() and wav_path.stat().st_size > 1024 * 1024:
        print(f"[SKIP] WAV exists: {wav_path} ({wav_path.stat().st_size} bytes)", flush=True)
        return

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg_exe, "-y", "-i", str(m4s_path),
        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
        str(wav_path),
    ]
    t0 = time.time()
    print("[FFMPEG] Transcoding to 16kHz mono PCM WAV...", flush=True)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({proc.returncode}): {proc.stderr[-1000:]}")
    print(f"[FFMPEG] Done in {time.time() - t0:.1f}s ({wav_path.stat().st_size} bytes)", flush=True)


def load_wav_as_float32(wav_path: Path) -> np.ndarray:
    """Read 16kHz mono PCM WAV directly via stdlib wave (bypasses PyAV >= 19 incompatibilities)."""
    with wave.open(str(wav_path), "rb") as wf:
        if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getframerate() != 16000:
            raise ValueError(
                f"Unexpected WAV format: ch={wf.getnchannels()} width={wf.getsampwidth()} rate={wf.getframerate()}"
            )
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def load_whisper_model(model_name: str, device: str) -> WhisperModel:
    """Load faster-whisper with float16 -> int8_float16 fallback."""
    compute_types = ["float16", "int8_float16"] if device == "cuda" else ["int8"]
    candidates = [model_name]
    if model_name == "large-v3-turbo":
        candidates.append("deepdml/faster-whisper-large-v3-turbo-ct2")

    last_err = None
    for m_name in candidates:
        for c_type in compute_types:
            try:
                t0 = time.time()
                print(f"[MODEL] Loading {m_name} (device={device}, compute_type={c_type})...", flush=True)
                model = WhisperModel(m_name, device=device, compute_type=c_type)
                print(f"[MODEL] Loaded in {time.time() - t0:.1f}s", flush=True)
                return model
            except Exception as exc:
                last_err = exc
                print(f"[MODEL] Failed {m_name} ({c_type}): {exc}", flush=True)
    raise RuntimeError(f"All model loading attempts failed: {last_err}")


def transcribe_part(
    model: WhisperModel,
    wav_path: Path,
    raw_txt_path: Path,
    merged_txt_path: Path,
    language: str,
    prompt: str,
) -> None:
    """Transcribe WAV to sentence-level and minute-merged transcripts."""
    audio_np = load_wav_as_float32(wav_path)
    print(f"[AUDIO] Loaded {len(audio_np) / 16000:.1f}s PCM audio", flush=True)

    t0 = time.time()
    segments, info = model.transcribe(
        audio_np,
        language=language,
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        condition_on_previous_text=False,
        initial_prompt=prompt,
    )
    print(f"[ASR] lang={info.language} ({info.language_probability:.2f}), dur={fmt_ts(info.duration)}", flush=True)

    buckets: dict[int, list[str]] = {}
    seg_count = 0
    last_end = 0.0
    last_5m = -1

    with open(raw_txt_path, "w", encoding="utf-8") as f:
        for seg in segments:
            text = seg.text.strip()
            if not text:
                continue
            seg_count += 1
            last_end = seg.end
            f.write(f"[{fmt_ts(seg.start)} - {fmt_ts(seg.end)}] {text}\n")
            if seg_count % 20 == 0:
                f.flush()
            buckets.setdefault(int(seg.start // 60), []).append(text)
            cur_5m = int(seg.start // 300)
            if cur_5m > last_5m:
                last_5m = cur_5m
                print(f"[ASR PROGRESS] {fmt_ts(seg.end)} / {fmt_ts(info.duration)} ({time.time() - t0:.1f}s)", flush=True)

    with open(merged_txt_path, "w", encoding="utf-8") as mf:
        for m_idx in sorted(buckets):
            mf.write(f"[{fmt_ts(m_idx * 60)}] {''.join(buckets[m_idx])}\n")

    content = merged_txt_path.read_text(encoding="utf-8")
    utf8_bytes = len(content.encode("utf-8"))
    lines = len(content.splitlines())
    rec_chunks = max(1, (utf8_bytes + 34999) // 35000)
    print(
        f"[DONE] {seg_count} segments in {time.time() - t0:.1f}s | Last end ts: {fmt_ts(last_end)}",
        flush=True,
    )
    print(
        f"[MERGED] {merged_txt_path} | Lines: {lines} | Chars: {len(content)} | "
        f"UTF-8 Bytes: {utf8_bytes} (suggest {rec_chunks} read_file chunks <=35KB)",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Bilibili DASH audio and transcribe via GPU faster-whisper.")
    parser.add_argument("--url", required=True, help="Bilibili video URL or BV ID")
    parser.add_argument("--part", default="1", help="Part number(s): '1', '1,2', or 'all' (default: 1)")
    parser.add_argument("--out-dir", default=".", help="Output directory for audio and transcripts")
    parser.add_argument(
        "--prompt",
        default="以下是中文视频或直播录播，请使用简体中文并加上标点符号。",
        help="Initial prompt with speaker/domain keywords",
    )
    parser.add_argument("--model", default="large-v3-turbo", help="faster-whisper model name (default: large-v3-turbo)")
    parser.add_argument("--device", default="cuda", choices=["cuda", "cpu"], help="Inference device (default: cuda)")
    parser.add_argument("--language", default="zh", help="Whisper language code (default: zh)")
    parser.add_argument("--audio-id", type=int, default=30216, help="Preferred Bilibili DASH audio ID (default: 30216)")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    bvid = extract_bvid(args.url)
    headers = build_headers(bvid)
    info = fetch_video_info(bvid, headers)
    print(f"[VIDEO] {info.get('title')} | owner={info.get('owner', {}).get('name')} | dur={fmt_ts(info.get('duration', 0))}")

    pages = info.get("pages") or [{"page": 1, "cid": info["cid"], "part": info.get("title", "")}]
    targets = select_parts(pages, args.part)
    model = load_whisper_model(args.model, args.device)

    for p in targets:
        p_num = int(p["page"])
        cid = int(p["cid"])
        print(f"\n=== Processing P{p_num} (cid={cid}): {p.get('part', '')} ===", flush=True)
        m4s_path = out_dir / f"{bvid}_p{p_num}_audio.m4s"
        wav_path = out_dir / f"{bvid}_p{p_num}_16k.wav"
        raw_txt = out_dir / f"transcript_{bvid}_p{p_num}.txt"
        merged_txt = out_dir / f"transcript_{bvid}_p{p_num}_merged.txt"

        download_dash_audio(bvid, cid, m4s_path, headers, args.audio_id)
        convert_to_16k_wav(m4s_path, wav_path)
        transcribe_part(model, wav_path, raw_txt, merged_txt, args.language, args.prompt)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
