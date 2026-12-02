"""Retranscribe a local audio/video interval and return timestamps on its source clock."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

import imageio_ffmpeg


SAMPLE_RATE = 16000


def parse_time(value):
    """Accept seconds, MM:SS, or HH:MM:SS, with optional fractional seconds."""
    fields = value.split(":")
    try:
        if len(fields) > 3:
            raise ValueError
        seconds = float(fields[-1])
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError
        if len(fields) > 1:
            if seconds >= 60 or any(not field.isdecimal() for field in fields[:-1]):
                raise ValueError
            minutes = int(fields[-2])
            if len(fields) == 3:
                if minutes >= 60:
                    raise ValueError
                seconds += int(fields[0]) * 3600
            seconds += minutes * 60
        return seconds
    except (ValueError, OverflowError) as exc:
        raise argparse.ArgumentTypeError(f"Invalid source time: {value}") from exc


def run_command(command, label, cwd=None):
    process = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if process.returncode:
        detail = (process.stderr or process.stdout).strip().splitlines()
        raise RuntimeError(f"{label} failed ({process.returncode}): {' '.join(detail[-4:])}")


def extract_clip(source, target, start, duration):
    run_command([
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-hide_banner", "-loglevel", "error", "-nostdin",
        "-ss", f"{start:.6f}", "-i", str(source),
        "-t", f"{duration:.6f}", "-map", "0:a:0",
        "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(target),
    ], "Audio extraction")
    with wave.open(str(target), "rb") as clip:
        frames = clip.getnframes()
    if not frames:
        raise ValueError("The requested interval contains no audio samples")
    if frames / SAMPLE_RATE < duration - 0.05:
        actual_end = start + frames / SAMPLE_RATE
        raise ValueError(f"The source ended near {actual_end:.3f}s before the requested end")
    return frames


def transcribe_clip(runtime, clip, language, work_dir):
    app = runtime / "audio-cpp"
    cli = app / "audiocpp_cli.exe"
    model = runtime / "models" / "Qwen3-ASR-1.7B-hf"
    aligner = runtime / "models" / "Qwen3-ForcedAligner-0.6B"
    vad = runtime / "models" / "silero_vad"
    for required in (
        cli, app / "ggml-cuda.dll", app / "cublas64_12.dll",
        model / "model.safetensors", aligner / "model.safetensors",
        vad / "silero_vad_16k.safetensors",
    ):
        if not required.is_file():
            raise FileNotFoundError(f"Qwen runtime file is missing: {required}")

    text_path = work_dir / "transcript.txt"
    words_path = work_dir / "words.json"
    run_command([
        str(cli), "--task", "asr", "--family", "qwen3_asr",
        "--backend", "cuda", "--model", str(model), "--language", language,
        "--audio", str(clip), "--text", "",
        "--text-out", str(text_path), "--words-out", str(words_path),
        "--session-option", f"qwen3_asr.forced_aligner_path={aligner}",
        "--session-option", f"qwen3_asr.vad_model_path={vad}",
        "--request-option", "preserve_punctuation=true",
    ], "Qwen transcription and alignment", cwd=app)
    return (
        text_path.read_text(encoding="utf-8-sig").strip(),
        json.loads(words_path.read_text(encoding="utf-8-sig")),
    )


def absolute_words(raw_words, source_start, clip_frames):
    words = []
    previous_end = 0
    for item in raw_words:
        start = item["start_sample"]
        end = item["end_sample"]
        if not previous_end <= start <= end <= clip_frames:
            raise ValueError("Qwen returned an out-of-range or overlapping word timestamp")
        words.append({
            "text": item["word"],
            "start_seconds": round(source_start + start / SAMPLE_RATE, 6),
            "end_seconds": round(source_start + end / SAMPLE_RATE, 6),
        })
        previous_end = end
    return words


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="Local source audio or video")
    parser.add_argument("--start", required=True, type=parse_time, help="Start on the source clock")
    parser.add_argument("--end", required=True, type=parse_time, help="End on the source clock")
    parser.add_argument("--output", required=True, type=Path, help="Path to the aligned JSON result")
    parser.add_argument("--language", default="Chinese", help="Qwen language hint (default: Chinese)")
    parser.add_argument("--runtime", type=Path, required=True, help="Directory containing the audio-cpp and models folders")
    args = parser.parse_args()
    if args.end <= args.start:
        parser.error("--end must be after --start")

    source = args.source.resolve()
    output = args.output.resolve()
    if not source.is_file():
        parser.error(f"Source file does not exist: {source}")
    if output == source or output.suffix.lower() != ".json":
        parser.error("--output must point to a separate JSON file")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".qwen-retranscribe-", dir=output.parent) as folder:
            work_dir = Path(folder)
            clip = work_dir / "clip.wav"
            frames = extract_clip(source, clip, args.start, args.end - args.start)
            text, raw_words = transcribe_clip(args.runtime.resolve(), clip, args.language, work_dir)
            words = absolute_words(raw_words, args.start, frames)
            if text and not words:
                raise ValueError("Qwen returned text without usable word timestamps")
            result = {
                "source": source.name,
                "start_seconds": args.start,
                "end_seconds": round(args.start + frames / SAMPLE_RATE, 6),
                "language_hint": args.language,
                "text": text,
                "words": words,
            }
            pending = work_dir / "result.json"
            pending.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            pending.replace(output)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, wave.Error) as exc:
        print(f"[QWEN ERROR] {exc}", file=sys.stderr)
        return 1

    print(f"[QWEN] {len(words)} aligned entries | source {args.start:.3f}s to {result['end_seconds']:.3f}s")
    print(f"[QWEN] {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
