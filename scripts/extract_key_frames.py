"""Extract key video frames from a Bilibili video or local MP4 for chalkboard/slide inspection."""

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg
import requests


def build_headers(bvid: str) -> dict:
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": f"https://www.bilibili.com/video/{bvid}",
    }


def fetch_json_with_retry(url: str, headers: dict, retries: int = 3) -> dict:
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(url, headers=headers, timeout=20)
            r.raise_for_status()
            if not r.text.strip():
                raise ValueError(f"Empty body (HTTP {r.status_code})")
            return r.json()
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(1.5 * attempt)
    raise RuntimeError(f"Request failed for {url}: {last_err}")


def extract_bvid(url_or_bvid: str) -> str:
    match = re.search(r"(BV[0-9A-Za-z]+)", url_or_bvid)
    if not match:
        raise ValueError(f"Could not find BV ID in: {url_or_bvid}")
    return match.group(1)


def download_bili_video(bvid: str, part: int, out_dir: Path, prefer_qn: int = 64) -> Path:
    """Download a readable Bilibili video stream (preferring 720p/480p for legible chalkboards)."""
    headers = build_headers(bvid)
    view_resp = fetch_json_with_retry(
        f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}",
        headers=headers,
    )
    if view_resp.get("code") != 0:
        raise RuntimeError(f"Bilibili view API error: {view_resp}")

    pages = view_resp["data"]["pages"]
    if part < 1 or part > len(pages):
        raise ValueError(f"Requested part {part} out of range (1..{len(pages)})")
    cid = pages[part - 1]["cid"]

    play_resp = fetch_json_with_retry(
        f"https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&qn={prefer_qn}&fnval=16",
        headers=headers,
    )
    if play_resp.get("code") != 0:
        raise RuntimeError(f"Bilibili playurl API error: {play_resp}")

    data = play_resp["data"]
    urls: list[str] = []
    ext = "mp4"
    dash = data.get("dash") or {}
    videos = dash.get("video") or []
    if videos:
        # Prefer AVC (codecs starting with avc1) near prefer_qn so ffmpeg decodes fast and cleanly
        avc = [v for v in videos if str(v.get("codecs", "")).startswith("avc")]
        pool = avc or videos
        pool.sort(key=lambda v: abs(int(v.get("id", 0)) - prefer_qn))
        chosen = pool[0]
        urls = [u for u in ([chosen.get("baseUrl")] + (chosen.get("backupUrl") or [])) if u]
        ext = "m4s"
    elif data.get("durl"):
        chosen = data["durl"][0]
        urls = [u for u in ([chosen.get("url")] + (chosen.get("backup_url") or [])) if u]
        ext = "mp4"

    if not urls:
        raise RuntimeError("No downloadable video stream returned by playurl API.")

    video_path = out_dir / f"{bvid}_p{part}_video.{ext}"
    if video_path.exists() and video_path.stat().st_size > 100_000:
        print(f"[CACHE] Reusing existing video stream: {video_path}", flush=True)
        return video_path

    print(f"[DOWNLOAD] Fetching {bvid} P{part} video stream -> {video_path}", flush=True)
    last_err = None
    for idx, stream_url in enumerate(urls):
        try:
            with requests.get(stream_url, headers=headers, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(video_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 512):
                        if chunk:
                            f.write(chunk)
            if video_path.stat().st_size > 100_000:
                print(f"[DOWNLOAD] Saved {video_path.stat().st_size:,} bytes", flush=True)
                return video_path
        except Exception as exc:
            last_err = exc
            print(f"[DOWNLOAD] URL #{idx} failed: {exc}", flush=True)
    raise RuntimeError(f"All video download URLs failed: {last_err}")


def extract_frames(
    source_video: Path,
    frames_dir: Path,
    interval_sec: int,
    timestamps: list[str] | None,
) -> list[Path]:
    frames_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    if timestamps:
        saved: list[Path] = []
        for ts in timestamps:
            safe_ts = ts.replace(":", "-")
            out_img = frames_dir / f"frame_{safe_ts}.jpg"
            cmd = [
                ffmpeg,
                "-y",
                "-ss",
                ts,
                "-i",
                str(source_video),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(out_img),
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            saved.append(out_img)
        print(f"[FRAMES] Extracted {len(saved)} targeted frames to {frames_dir}", flush=True)
        return saved

    pattern = frames_dir / "frame_%04d.jpg"
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(source_video),
        "-vf",
        f"fps=1/{interval_sec}",
        "-q:v",
        "2",
        str(pattern),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    saved = sorted(frames_dir.glob("frame_*.jpg"))
    print(
        f"[FRAMES] Extracted {len(saved)} periodic frames (every {interval_sec}s) to {frames_dir}",
        flush=True,
    )
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract video frames from a Bilibili video or local MP4 for chalkboard/slide verification."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--url", help="Bilibili video URL or BV ID")
    group.add_argument("--video", help="Path to an existing local MP4/M4S/MKV file")
    parser.add_argument("--part", type=int, default=1, help="Bilibili video part number (default: 1)")
    parser.add_argument("--out-dir", required=True, help="Output directory for downloaded stream and frames/")
    parser.add_argument(
        "--interval",
        type=int,
        default=20,
        help="Sampling interval in seconds when --timestamps is not given (default: 20)",
    )
    parser.add_argument(
        "--timestamps",
        nargs="+",
        default=None,
        help="Optional explicit HH:MM:SS timestamps to capture (e.g. 00:05:00 00:14:55 00:40:20)",
    )
    parser.add_argument("--qn", type=int, default=64, help="Preferred Bilibili quality code (default: 64 / 720p)")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.video:
        source_video = Path(args.video).resolve()
        if not source_video.exists():
            raise FileNotFoundError(f"Video file not found: {source_video}")
    else:
        bvid = extract_bvid(args.url)
        source_video = download_bili_video(bvid, args.part, out_dir, prefer_qn=args.qn)

    extract_frames(source_video, out_dir / "frames", args.interval, args.timestamps)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
