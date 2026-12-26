---
name: gemini-hyperframes-shorts
description: Make vertical YouTube Shorts with the connected free pipeline — Gemini writes the scene script, HyperFrames animates HTML scenes, Whisper makes word-timed karaoke subtitles, FFmpeg mixes and exports. Use for TownVerse Hindi and ToolIn60 AI videos, especially when AI video generation limits are hit.
---

# Gemini → HyperFrames → Whisper → FFmpeg Shorts

Pipeline code: `~/workspace/video-pipeline/pipeline.py`
(also pushed to https://github.com/karanvirxyz737-blip/Shorts-maker under
`video-pipeline/` so Karan can pull it in AntiGem).

## Flow

1. **Gemini `plan`** — script as scene JSON. Key comes from the Muse
   `custom.gemini` connector (secure vault) or `GEMINI_API_KEY` env in
   AntiGem. Never put the key in a file, chat or GitHub. Default model
   `gemini-3.8-flash` (free tier), override with `--model` / `GEMINI_MODEL`.
2. **HyperFrames `build` + `render`** — heygen-com/hyperframes (Apache-2.0),
   Node 22+ and FFmpeg required, runs via `npx hyperframes@0.10.73`.
   Always `hyperframes check` before render (the pipeline does this).
   Optional `scene1.png…` images become full-frame zooming backgrounds.
3. **Whisper `subs`** — default engine is HyperFrames' built-in whisper.cpp
   (`hyperframes transcribe --engine whisper`), model `small` for Hindi,
   `small.en` for English. `--engine faster-whisper` if pip package exists.
   Output is karaoke ASS with word-level timing.
4. **FFmpeg `finish`** — voice + music mix, burn ASS, loudnorm -14 LUFS,
   1080×1920 H.264 final, verified with ffprobe.

## Commands

```bash
cd ~/workspace/video-pipeline
python3 pipeline.py all --channel townverse --topic "<topic>" \
  --voice voice.mp3 --music music.mp3 --out final.mp4
python3 pipeline.py all --scene example-scene.json --out final.mp4  # offline test
```

Hindi voice, free and local: `npx hyperframes tts "<dialogue>" --lang hi -o voice.wav`

## Rules

- TownVerse: Aarav (blue hoodie), Rahul (red jacket), Priya (pink hoodie),
  Sameer (green shirt); Roman Hindi dialogue, Hindi subtitles, no narrator,
  hook in 2 seconds, cliffhanger end card.
- Original stories only — trending *format* yes, copied script/music/
  footage never (copyright strike risk).
- Upload pack from Gemini JSON: title, description, tags, pinned comment.
  Audience Not made for kids, comments ON.
- Karan is a beginner with terminal: one short copy-paste command at a time
  when he runs things in AntiGem himself.
- If Gemini key is missing, `build`/`render`/`finish` still work from a
  scene JSON Muse writes directly — do not block the video on the key.
