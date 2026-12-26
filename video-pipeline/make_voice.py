#!/usr/bin/env python3
"""Hindi character voices for a scene JSON, timed to each scene.

Uses HyperFrames' free local Kokoro TTS (`hyperframes tts --lang hi`;
needs `pip install kokoro-onnx soundfile` in the venv named by
HYPERFRAMES_PYTHON). Each dialogue line is generated, sped up if it
overruns its scene, padded with silence to exactly the scene duration,
then concatenated with 2s silence for the end card. Output lines up with
the HyperFrames render, so Whisper subtitles stay in sync.
"""
import argparse
import json
import os
import subprocess
from pathlib import Path

VOICES = {  # speaker -> Kokoro voice id
    "Aarav": "am_adam",
    "Rahul": "am_michael",
    "Sameer": "am_adam",
    "Priya": "af_heart",
}
DEFAULT = "am_adam"
HF_VERSION = "0.10.73"


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return float(out.stdout.strip())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", default="dragon-sword-scene.json")
    ap.add_argument("--out", default="voice-full.mp3")
    ap.add_argument("--workdir", default="voice-lines")
    ap.add_argument("--lang", default="hi")
    args = ap.parse_args()

    scene = json.loads(Path(args.scene).read_text(encoding="utf-8"))
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.setdefault("HYPERFRAMES_NO_TELEMETRY", "1")
    base = Path(__file__).resolve().parent
    env.setdefault("TMPDIR", str(base / ".tmp"))
    if Path("/hf-cache").exists():
        env.setdefault("HYPERFRAMES_CACHE_DIR", "/hf-cache")
    venv_python = base / ".venv" / "bin" / "python"
    if venv_python.exists():
        env.setdefault("HYPERFRAMES_PYTHON", str(venv_python))

    parts = []
    for i, s in enumerate(scene["scenes"]):
        voice = VOICES.get(s.get("speaker", ""), DEFAULT)
        raw = work / f"line{i:02d}.wav"
        subprocess.run(
            ["npx", "--yes", f"hyperframes@{HF_VERSION}", "tts",
             s["dialogue"], "--lang", args.lang, "--voice", voice,
             "-o", str(raw.resolve())],
            env=env, check=True, capture_output=True, text=True)
        target = float(s.get("duration", 4))
        got = duration(raw)
        fitted = work / f"fit{i:02d}.wav"
        tempo = max(1.0, got / max(0.5, target - 0.25))
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(raw),
             "-af", f"atempo={tempo:.3f},apad,atrim=0:{target},"
                    f"aresample=48000",
             "-ac", "2", str(fitted)], check=True)
        parts.append(fitted)
        print(f"{s.get('speaker')}: {got:.1f}s -> {target:.1f}s "
              f"(tempo {tempo:.2f}) {s['dialogue'][:50]}", flush=True)
    silence = work / "endcard.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "anullsrc=r=48000:cl=stereo", "-t", "2", str(silence)],
        check=True)
    parts.append(silence)
    listing = work / "concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", str(listing), "-c:a", "libmp3lame", "-b:a", "192k", args.out],
        check=True)
    print(f"Wrote {args.out} — {duration(Path(args.out)):.1f}s")


if __name__ == "__main__":
    main()
