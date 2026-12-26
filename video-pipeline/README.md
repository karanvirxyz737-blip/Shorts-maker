# Gemini → HyperFrames → Whisper → FFmpeg pipeline

One connected pipeline for Karan's Shorts (TownVerse Hindi + ToolIn60 AI).
Free tools only, no watermark.

```
Gemini (script + scene JSON)
   ↓
HyperFrames (animated HTML scenes, 1080×1920, GSAP)
   ↓  headless Chrome + FFmpeg render
Whisper (word-level timestamps → karaoke ASS subtitles)
   ↓
FFmpeg (voice + music mix, burn subtitles, loudness, final MP4)
```

| Step | Tool | What it does |
|---|---|---|
| `plan` | Gemini API (`gemini-3.8-flash`, free tier) | Writes title, hook, scenes, dialogue, visuals, upload pack as JSON |
| `build` | HyperFrames ([heygen-com/hyperframes](https://github.com/heygen-com/hyperframes), Apache-2.0) | Scene JSON → animated HTML composition |
| `render` | HyperFrames CLI + FFmpeg | `hyperframes check`, then render to MP4 |
| `subs` | Whisper (HyperFrames whisper.cpp, or [faster-whisper](https://github.com/SYSTRAN/faster-whisper)) | Voice audio → word timestamps → karaoke `.ass` |
| `finish` | FFmpeg | Mix voice/music, burn subtitles, -14 LUFS, 1080×1920 final |

## Setup (once)

Needs Node.js 22+ and FFmpeg on PATH. HyperFrames itself runs via `npx`,
nothing to install globally:

```bash
node --version    # 22 or newer
ffmpeg -version
npx hyperframes doctor
```

Gemini key (free, no card): create one at Google AI Studio
(aistudio.google.com → Get API key → Create API key), then either

- **In Muse:** paste it only into the secure card Muse shows you — it is
  stored in the secure vault as the `custom.gemini` connector and never
  written to a file, or
- **In AntiGem / your own terminal:** `export GEMINI_API_KEY=your-key`
  (never commit it to GitHub).

Optional, only for the faster-whisper engine: `pip install faster-whisper`.
The default HyperFrames whisper.cpp engine needs no pip install; it builds
itself on first transcription. Use model `small` for Hindi, `small.en` for
English.

## Use

Whole pipeline, Gemini writes the script:

```bash
python3 pipeline.py all --channel townverse \
  --topic "Aarav ko 300 saal purani talwaar mili" \
  --voice voice.mp3 --music music.mp3 --out final.mp4
```

No key / offline test with the sample script:

```bash
python3 pipeline.py all --scene example-scene.json --out final.mp4
```

Step by step:

```bash
python3 pipeline.py plan  --topic "..." --out scene.json
python3 pipeline.py build --scene scene.json --project project --assets images/
python3 pipeline.py render --project project --out render.mp4
python3 pipeline.py subs  --audio voice.mp3 --language hi --out subs.ass
python3 pipeline.py finish --video render.mp4 --voice voice.mp3 \
  --music music.mp3 --subs subs.ass --out final.mp4
```

Scene images are optional: put `scene1.png`, `scene2.png`, … in the assets
folder and they become full-frame backgrounds with a slow zoom. Without
images, scenes render as animated gradient cards with big visual text —
good for ToolIn60, and a safe fallback when AI image/video limits are hit.

Hindi voice without recording: `pip install kokoro-onnx soundfile` once,
then `npx hyperframes tts "dialogue" --lang hi -o voice.wav`
(local Kokoro model, free).

## Notes

- Original stories only. Same *format* as trending videos, never copied
  scripts, music or footage — that protects the channel from copyright
  strikes.
- Upload defaults stay: audience **Not made for kids**, comments **ON**.
- `HYPERFRAMES_NO_TELEMETRY=1` is set by the pipeline; caches live in
  `.hyperframes-cache/` beside the script.
