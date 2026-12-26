#!/usr/bin/env python3
"""Gemini -> HyperFrames -> Whisper -> FFmpeg pipeline for vertical Shorts.

Flow
----
1. plan   : Gemini writes a scene-by-scene JSON script (dialogue, visuals,
            durations, upload pack). Needs a Gemini API key: either the
            Muse custom connector `custom.gemini` (secure vault, no key in
            files) or GEMINI_API_KEY in the environment (AntiGem / local).
2. build  : scene JSON -> HyperFrames composition (index.html, 1080x1920,
            GSAP seekable animations, optional scene images).
3. render : `npx hyperframes render` (headless Chrome + FFmpeg) -> MP4.
4. subs   : Whisper word-level timestamps -> karaoke ASS subtitles.
            Engines: HyperFrames' built-in whisper.cpp (`hyperframes
            transcribe --engine whisper`) or faster-whisper if installed.
5. finish : FFmpeg mixes voice + music, burns ASS subtitles, loudness
            normalises, exports final 1080x1920 MP4 and verifies with ffprobe.

Every step also works alone, and `build`/`render`/`finish` need no API key,
so the pipeline is testable offline with example-scene.json.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

GEMINI_HOST = "generativelanguage.googleapis.com"
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
HF_VERSION = "0.10.73"

CHARACTERS = {
    "townverse": (
        "Fixed characters, always the same: Aarav (black hair, blue hoodie), "
        "Rahul (brown hair, red jacket), Priya (brown hair, pink hoodie), "
        "Sameer (blond hair, green shirt). Natural everyday Roman Hindi "
        "dialogue, Hindi subtitles, no narrator. Original story only, never "
        "copy another creator's script, music or footage."
    ),
    "toolin60": (
        "USA audience, English. One AI tool / automation trick per video, "
        "hook in the first 2 seconds, loopable ending that replays the hook."
    ),
}


def run(cmd: list[str], cwd: Path | None = None, env_extra: dict | None = None) -> None:
    env = dict(os.environ)
    env.setdefault("HYPERFRAMES_NO_TELEMETRY", "1")
    base = Path(__file__).resolve().parent
    env.setdefault("HYPERFRAMES_EXTRACT_CACHE_DIR", str(base / ".hyperframes-frames"))
    # Renders write large temp files; /tmp here is only 512 MB.
    tmp = base / ".tmp"
    tmp.mkdir(exist_ok=True)
    env.setdefault("TMPDIR", str(tmp))
    # HyperFrames refuses to download Chrome into a group-writable ~/.cache
    # (this machine: home and workspace are group-writable, /tmp is only
    # 512 MB). A private cache dir at the filesystem root works here; on a
    # normal machine / AntiGem this fails quietly and the default is used.
    if "HYPERFRAMES_CACHE_DIR" not in env and "PUPPETEER_EXECUTABLE_PATH" not in env:
        try:
            cache = Path("/hf-cache")
            cache.mkdir(exist_ok=True)
            cache.chmod(0o700)
            env["HYPERFRAMES_CACHE_DIR"] = str(cache)
        except OSError:
            pass
    if env_extra:
        env.update(env_extra)
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


# ---------------------------------------------------------------- Gemini --

def gemini_generate(prompt: str, model: str = DEFAULT_MODEL) -> str:
    """One generateContent call. Key comes from env or Muse secure vault."""
    url = f"https://{GEMINI_HOST}/v1beta/models/{model}:generateContent"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json",
                             "temperature": 0.9},
    }).encode()
    request = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json"}, method="POST")

    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if key:
        request.add_header("x-goog-api-key", key)
    else:
        # Muse custom connector: the real key stays in the secure vault and
        # is swapped in only on this approved host. Never stored in files.
        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        try:
            from dynamic_credentials import add_surrogate_to_request
            add_surrogate_to_request(request, "custom.gemini",
                                     allowed_hosts=[GEMINI_HOST])
        except Exception as exc:  # noqa: BLE001 - report, don't guess
            raise SystemExit(
                "No Gemini key available. Either connect the Gemini API key "
                "in Muse (secure card) or set GEMINI_API_KEY in your "
                f"environment. Detail: {exc}") from exc

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):  # noqa: ANN002
            raise RuntimeError("redirect refused, verify the endpoint")

    with urllib.request.build_opener(NoRedirect()).open(request, timeout=120) as resp:
        payload = json.loads(resp.read().decode())
    try:
        return payload["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as exc:
        raise SystemExit(f"Unexpected Gemini response: {json.dumps(payload)[:500]}") from exc


def cmd_plan(args: argparse.Namespace) -> None:
    channel = CHARACTERS[args.channel]
    prompt = f"""You write viral vertical YouTube Shorts scripts.
Channel rules: {channel}
Topic: {args.topic}
Target length: about {args.seconds} seconds, {args.scenes} scenes.
First scene must be a shocking hook in under 2 seconds. Last scene must end
on a cliffhanger that makes viewers comment for Part 2.
Reply with ONLY valid JSON in exactly this shape:
{{"title": "...", "hook": "...", "language": "hi-roman or en",
  "scenes": [{{"speaker": "Aarav", "dialogue": "one short line",
               "visual": "what is on screen, for image generation",
               "duration": 4, "bg": ["#1a1a40", "#0d0d26"]}}],
  "end_card": "PART 2 ke liye comment karo!",
  "upload": {{"title": "...", "description": "...",
              "tags": ["Roblox", "Shorts"], "pinned_comment": "..."}}}}
Scene durations must add up to about {args.seconds} seconds."""
    text = gemini_generate(prompt, model=args.model)
    scene = json.loads(text)
    out = Path(args.out)
    out.write_text(json.dumps(scene, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out} — {len(scene.get('scenes', []))} scenes, "
          f"title: {scene.get('title')}")


# ----------------------------------------------------------------- build --

SCENE_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1920px;overflow:hidden;background:#000;
  font-family:Arial,Helvetica,sans-serif}
#root{position:relative;width:1080px;height:1920px}
.scene{position:absolute;inset:0;display:flex;flex-direction:column;
  align-items:center;justify-content:center;padding:90px 70px;text-align:center}
.scene img.bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.visual{position:relative;color:#fff;font-size:64px;font-weight:800;
  line-height:1.15;text-shadow:0 6px 30px rgba(0,0,0,.8)}
.speaker{position:relative;margin-top:56px;color:#ffd93d;font-size:52px;
  font-weight:700;letter-spacing:.04em;text-transform:uppercase}
.dialogue{position:absolute;left:60px;right:60px;bottom:230px;color:#fff;
  background:rgba(0,0,0,.72);border-radius:28px;padding:34px 40px;
  font-size:58px;font-weight:700;line-height:1.25}
#progress{position:absolute;left:0;bottom:0;height:14px;width:100%;
  background:rgba(255,255,255,.25)}
#progress-fill{height:100%;width:0;background:#ff0033}
#endcard{position:absolute;inset:0;display:flex;align-items:center;
  justify-content:center;background:#0d0d26;color:#fff;font-size:84px;
  font-weight:900;text-align:center;padding:80px;line-height:1.2}
"""


def build_html(scene: dict, assets: Path | None,
               hide_dialogue: bool = False) -> tuple[str, float]:
    scenes = scene["scenes"]
    total = sum(float(s.get("duration", 4)) for s in scenes) + 2.0  # end card
    blocks, tweens, t = [], [], 0.0
    for i, s in enumerate(scenes):
        dur = float(s.get("duration", 4))
        bg = s.get("bg") or ["#1a1a40", "#0d0d26"]
        img = ""
        if assets and (assets / f"scene{i + 1}.png").exists():
            img = f'<img class="bg" src="assets/scene{i + 1}.png" alt=""/>'
        blocks.append(f"""
    <section id="scene{i}" class="scene clip" data-start="{t:.2f}"
      data-duration="{dur:.2f}" data-track-index="0"
      style="background:linear-gradient(160deg,{bg[0]},{bg[1]})">
      {img}
      <div class="visual" id="visual{i}">{html.escape(s.get('visual', ''))}</div>
      <div class="speaker" id="speaker{i}">{html.escape(s.get('speaker', ''))}</div>
      <div class="dialogue" id="dialogue{i}">{html.escape(s.get('dialogue', ''))}</div>
    </section>""")
        tweens.append(
            f'tl.fromTo("#visual{i}",{{scale:.8,opacity:0}},'
            f'{{scale:1,opacity:1,duration:.45,ease:"back.out(1.7)"}},{t:.2f});'
            f'tl.fromTo("#dialogue{i}",{{y:80,opacity:0}},'
            f'{{y:0,opacity:1,duration:.35,ease:"power3.out"}},{t + 0.15:.2f});'
            f'tl.to("#scene{i}",{{scale:1.06,duration:{dur:.2f},ease:"none"}},{t:.2f});')
        t += dur
    end = html.escape(scene.get("end_card", "PART 2 ke liye comment karo!"))
    blocks.append(f"""
    <div id="endcard" class="clip" data-start="{t:.2f}" data-duration="2"
      data-track-index="0">{end}</div>""")
    tweens.append(
        f'tl.fromTo("#endcard",{{opacity:0,scale:.9}},'
        f'{{opacity:1,scale:1,duration:.4,ease:"back.out(2)"}},{t:.2f});'
        f'tl.fromTo("#progress-fill",{{width:"0%"}},'
        f'{{width:"100%",duration:{total:.2f},ease:"none"}},0);')
    extra_css = ".dialogue{display:none}" if hide_dialogue else ""
    doc = f"""<!doctype html>
<html lang="en" data-resolution="portrait">
<head><meta charset="UTF-8"/>
<meta name="viewport" content="width=1080, height=1920"/>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>{SCENE_CSS}{extra_css}</style></head>
<body>
<div id="root" data-composition-id="main" data-start="0"
  data-duration="{total:.2f}" data-width="1080" data-height="1920">
{''.join(blocks)}
  <div id="progress"><div id="progress-fill"></div></div>
</div>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{ paused: true }});
{''.join(tweens)}
window.__timelines["main"] = tl;
tl.seek(0);
</script>
</body></html>"""
    return doc, total


def cmd_build(args: argparse.Namespace) -> None:
    scene = json.loads(Path(args.scene).read_text(encoding="utf-8"))
    project = Path(args.project)
    project.mkdir(parents=True, exist_ok=True)
    assets = Path(args.assets) if args.assets else None
    if assets and assets.exists():
        dest = project / "assets"
        dest.mkdir(exist_ok=True)
        for png in assets.glob("scene*.png"):
            shutil.copy(png, dest / png.name)
    doc, total = build_html(scene, project / "assets",
                            hide_dialogue=getattr(args, "hide_dialogue", False))
    (project / "index.html").write_text(doc, encoding="utf-8")
    (project / "hyperframes.json").write_text(json.dumps(
        {"name": project.name, "resolution": "portrait"}, indent=2))
    (project / "package.json").write_text(json.dumps({
        "name": project.name, "private": True, "type": "module",
        "scripts": {
            "dev": f"npx --yes hyperframes@{HF_VERSION} preview",
            "check": f"npx --yes hyperframes@{HF_VERSION} check",
            "render": f"npx --yes hyperframes@{HF_VERSION} render",
        }}, indent=2))
    print(f"Built {project}/index.html — {len(scene['scenes'])} scenes, "
          f"{total:.1f}s total")


def cmd_render(args: argparse.Namespace) -> None:
    project = Path(args.project)
    run(["npx", "--yes", f"hyperframes@{HF_VERSION}", "check"], cwd=project)
    cmd = ["npx", "--yes", f"hyperframes@{HF_VERSION}", "render",
           "-o", str(Path(args.out).resolve())]
    if args.fps:
        cmd += ["--fps", str(args.fps)]
    run(cmd, cwd=project)


# ------------------------------------------------------------------ subs --

def ass_time(sec: float) -> str:
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def words_to_ass(words: list[dict], out: Path, per_line: int = 4) -> None:
    """Word timestamps -> karaoke ASS (highlight sweeps word by word)."""
    lines = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920",
        "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Alignment, MarginL, MarginR, MarginV",
        "Style: Karaoke,Arial,64,&H0000FFFF,&H00FFFFFF,&H00000000,&H96000000,"
        "-1,2,60,60,260",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Text",
    ]
    chunks, chunk = [], []
    for w in words:
        if chunk and (len(chunk) >= per_line or
                      w["start"] - chunk[-1]["end"] > 0.6):
            chunks.append(chunk)
            chunk = []
        chunk.append(w)
    if chunk:
        chunks.append(chunk)
    for chunk in chunks:
        text = "".join(
            f"{{\\kf{max(1, round((w['end'] - w['start']) * 100))}}}"
            f"{w['word'].strip()} " for w in chunk).strip()
        lines.append(f"Dialogue: 0,{ass_time(chunk[0]['start'])},"
                     f"{ass_time(chunk[-1]['end'])},Karaoke,{text}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out} — {len(words)} words")


def cmd_subs(args: argparse.Namespace) -> None:
    audio, out = Path(args.audio), Path(args.out)
    if args.engine == "faster-whisper":
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise SystemExit("faster-whisper not installed: "
                             "pip install faster-whisper  (or use "
                             "--engine hyperframes, which needs no pip)")
        model = WhisperModel(args.model, device="cpu", compute_type="int8")
        segments, _ = model.transcribe(
            str(audio), language=args.language or None,
            word_timestamps=True, vad_filter=True)
        words = [{"word": w.word, "start": w.start, "end": w.end}
                 for seg in segments for w in (seg.words or [])]
    else:  # HyperFrames' built-in whisper.cpp, auto-builds on first use
        project = Path(args.project)
        project.mkdir(parents=True, exist_ok=True)
        if not getattr(args, "transcript", None):
            run(["npx", "--yes", f"hyperframes@{HF_VERSION}", "transcribe",
                 str(audio.resolve()), "--engine", "whisper",
                 "--model", args.model,
                 *(["--language", args.language] if args.language else []),
                 "--dir", str(project.resolve())])
        transcript = json.loads(Path(
            getattr(args, "transcript", None) or
            project / "transcript.json").read_text(encoding="utf-8"))
        raw = transcript if isinstance(transcript, list) else \
            transcript.get("words") or transcript.get("segments") or []
        words = [{"word": w.get("word") or w.get("text", ""),
                  "start": float(w["start"]), "end": float(w["end"])}
                 for w in raw if (w.get("word") or w.get("text"))]
    if not words:
        raise SystemExit("Whisper returned no words — check the audio file.")
    if getattr(args, "scene", None):
        # Whisper timings are good but small models garble Roman Hindi.
        # Keep its word timings, replace text with the known script,
        # aligned scene by scene.
        scene = json.loads(Path(args.scene).read_text(encoding="utf-8"))
        corrected, t = [], 0.0
        for s in scene["scenes"]:
            dur = float(s.get("duration", 4))
            script_words = s.get("dialogue", "").split()
            heard = [w for w in words if t <= w["start"] < t + dur]
            start = heard[0]["start"] if heard else t + 0.1
            end = heard[-1]["end"] if heard else t + dur * 0.8
            span = max(0.5, end - start)
            for j, word in enumerate(script_words):
                corrected.append({
                    "word": word,
                    "start": start + span * j / len(script_words),
                    "end": start + span * (j + 1) / len(script_words)})
            t += dur
        print(f"Script-corrected {len(words)} Whisper words -> "
              f"{len(corrected)} subtitle words")
        words = corrected
    words_to_ass(words, out)


# ---------------------------------------------------------------- finish --

def cmd_finish(args: argparse.Namespace) -> None:
    video, out = Path(args.video), Path(args.out)
    inputs = ["-i", str(video)]
    filters, audio_labels = [], []
    idx = 1
    if args.voice:
        inputs += ["-i", args.voice]
        filters.append(f"[{idx}:a]loudnorm=I=-14:TP=-1.5,aresample=48000[voice]")
        audio_labels.append("[voice]")
        idx += 1
    if args.music:
        inputs += ["-stream_loop", "-1", "-i", args.music]
        filters.append(f"[{idx}:a]volume={args.music_volume},"
                       f"aresample=48000[music]")
        audio_labels.append("[music]")
        idx += 1
    if not audio_labels:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a",
             "-show_entries", "stream=index", "-of", "csv=p=0", str(video)],
            capture_output=True, text=True)
        if probe.stdout.strip():  # keep the rendered audio, just normalise it
            filters.append("[0:a]loudnorm=I=-14:TP=-1.5,aresample=48000[aout]")
        else:  # silent render: add a silent track so players/YouTube accept it
            inputs += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
            filters.append(f"[{idx}:a]aresample=48000[aout]")
    elif len(audio_labels) == 1:
        filters.append(f"{audio_labels[0]}anull[aout]")
    else:
        filters.append(f"{''.join(audio_labels)}amix=inputs={len(audio_labels)}"
                       f":duration=first:dropout_transition=0[aout]")
    vfilter = "scale=1080:1920:force_original_aspect_ratio=decrease," \
              "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,fps=30"
    if args.subs:
        subs = str(Path(args.subs).resolve()).replace(":", "\\:")
        vfilter += f",ass='{subs}'"
    filters.append(f"[0:v]{vfilter}[vout]")
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264",
         "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-shortest",
         "-movflags", "+faststart", str(out)])
    run(["ffprobe", "-v", "error", "-show_entries",
         "format=duration:stream=codec_type,width,height",
         "-of", "default=noprint_wrappers=1", str(out)])
    print(f"Final video: {out}")


def cmd_all(args: argparse.Namespace) -> None:
    """plan (optional) -> build -> render -> subs (if voice) -> finish."""
    if args.topic:
        cmd_plan(argparse.Namespace(
            channel=args.channel, topic=args.topic, seconds=args.seconds,
            scenes=args.scenes, model=args.model, out=args.scene))
    cmd_build(argparse.Namespace(scene=args.scene, project=args.project,
                                 assets=args.assets))
    raw = str(Path(args.project) / "render.mp4")
    cmd_render(argparse.Namespace(project=args.project, out=raw, fps=args.fps))
    subs = None
    if args.voice:
        subs = str(Path(args.project) / "subs.ass")
        cmd_subs(argparse.Namespace(
            audio=args.voice, out=subs, engine=args.subs_engine,
            model=args.whisper_model, language=args.language,
            project=args.project))
    cmd_finish(argparse.Namespace(
        video=raw, out=args.out, voice=args.voice, music=args.music,
        music_volume=0.18, subs=subs))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    plan = sub.add_parser("plan", help="Gemini writes the scene JSON")
    plan.add_argument("--topic", required=True)
    plan.add_argument("--channel", choices=CHARACTERS, default="townverse")
    plan.add_argument("--seconds", type=int, default=60)
    plan.add_argument("--scenes", type=int, default=10)
    plan.add_argument("--model", default=DEFAULT_MODEL)
    plan.add_argument("--out", default="scene.json")
    plan.set_defaults(fn=cmd_plan)

    build = sub.add_parser("build", help="scene JSON -> HyperFrames HTML")
    build.add_argument("--scene", default="scene.json")
    build.add_argument("--project", default="project")
    build.add_argument("--assets", help="folder with scene1.png, scene2.png…")
    build.add_argument("--hide-dialogue", action="store_true",
                       help="hide dialogue boxes (Whisper karaoke subs instead)")
    build.set_defaults(fn=cmd_build)

    render = sub.add_parser("render", help="HyperFrames check + render MP4")
    render.add_argument("--project", default="project")
    render.add_argument("--out", default="render.mp4")
    render.add_argument("--fps", type=int)
    render.set_defaults(fn=cmd_render)

    subs = sub.add_parser("subs", help="Whisper word timestamps -> ASS")
    subs.add_argument("--audio", required=True)
    subs.add_argument("--out", default="subs.ass")
    subs.add_argument("--engine", choices=["hyperframes", "faster-whisper"],
                      default="hyperframes")
    subs.add_argument("--model", default="small",
                      help="multilingual small for Hindi; small.en for English")
    subs.add_argument("--language", default="hi")
    subs.add_argument("--project", default="project")
    subs.add_argument("--transcript", help="reuse an existing transcript.json")
    subs.add_argument("--scene", help="scene JSON to correct subtitle text")
    subs.set_defaults(fn=cmd_subs)

    finish = sub.add_parser("finish", help="FFmpeg mix + burn subs + export")
    finish.add_argument("--video", required=True)
    finish.add_argument("--out", default="final.mp4")
    finish.add_argument("--voice")
    finish.add_argument("--music")
    finish.add_argument("--music-volume", type=float, default=0.18)
    finish.add_argument("--subs", help="ASS file from the subs step")
    finish.set_defaults(fn=cmd_finish)

    allp = sub.add_parser("all", help="whole pipeline in one command")
    allp.add_argument("--topic", help="omit to reuse an existing scene JSON")
    allp.add_argument("--channel", choices=CHARACTERS, default="townverse")
    allp.add_argument("--seconds", type=int, default=60)
    allp.add_argument("--scenes", type=int, default=10)
    allp.add_argument("--model", default=DEFAULT_MODEL)
    allp.add_argument("--scene", default="scene.json")
    allp.add_argument("--project", default="project")
    allp.add_argument("--assets")
    allp.add_argument("--voice")
    allp.add_argument("--music")
    allp.add_argument("--language", default="hi")
    allp.add_argument("--whisper-model", default="small")
    allp.add_argument("--subs-engine", choices=["hyperframes", "faster-whisper"],
                      default="hyperframes")
    allp.add_argument("--fps", type=int)
    allp.add_argument("--out", default="final.mp4")
    allp.set_defaults(fn=cmd_all)

    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
