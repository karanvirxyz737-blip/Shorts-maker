#!/usr/bin/env python3
"""
Shorts Maker - turn scene images + dialogue into a vertical YouTube Short.

Free and simple: Python standard library + FFmpeg only. No pip installs.
Works on Android (AntiGem / Termux Linux), Windows, Mac and Linux.

Usage:
    python shorts_maker.py example/project.json
    python shorts_maker.py my-video/project.json -o my-video.mp4
    python shorts_maker.py init my-new-video      # create a starter project

See README.md for the full config format.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap

VERSION = "1.0.0"

# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------

def die(message):
    print(f"\nERROR: {message}", file=sys.stderr)
    sys.exit(1)


def find_ffmpeg():
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        die(
            "FFmpeg was not found on this device.\n"
            "  AntiGem / Termux (Android):  pkg install ffmpeg\n"
            "  Ubuntu / Debian:             sudo apt install ffmpeg\n"
            "  Mac (Homebrew):              brew install ffmpeg\n"
            "  Windows:                     winget install Gyan.FFmpeg\n"
            "Then run this tool again."
        )
    return ffmpeg, ffprobe


FONT_CANDIDATES = [
    # Linux / AntiGem / Termux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/data/data/ai.antigem/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    # Mac
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    # Windows
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def find_font(configured=None):
    """Find a bold font for titles/subtitles, or explain how to get one."""
    if configured:
        if os.path.isfile(configured):
            return configured
        die(f"Font file from config not found: {configured}")
    for path in FONT_CANDIDATES:
        if os.path.isfile(path):
            return path
    # Ask fontconfig, if present
    fc_match = shutil.which("fc-match")
    if fc_match:
        try:
            out = subprocess.run(
                [fc_match, "-f", "%{file}", "DejaVu Sans:bold"],
                capture_output=True, text=True, timeout=10,
            ).stdout.strip()
            if out and os.path.isfile(out):
                return out
        except Exception:
            pass
    die(
        "No bold font found for titles/subtitles.\n"
        "  AntiGem / Termux (Android):  pkg install ttf-dejavu\n"
        "  Ubuntu / Debian:             sudo apt install fonts-dejavu-core\n"
        "Or set \"font\": \"path/to/YourFont-Bold.ttf\" in your project.json."
    )


def esc_filter_path(path):
    """Escape a file path for use inside an FFmpeg filter argument."""
    return (
        path.replace("\\", "/")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def audio_duration(ffprobe, path):
    out = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path],
        capture_output=True, text=True,
    ).stdout.strip()
    try:
        return float(out)
    except ValueError:
        die(f"Could not read audio file (is it a valid mp3/wav?): {path}")


def resolve(base_dir, path, what):
    """Resolve a config path relative to the project.json folder."""
    full = path if os.path.isabs(path) else os.path.join(base_dir, path)
    if not os.path.isfile(full):
        die(f"{what} not found: {full}\nCheck the path in your project.json.")
    return full


# ----------------------------------------------------------------------------
# Project loading / timing
# ----------------------------------------------------------------------------

def load_project(config_path):
    if not os.path.isfile(config_path):
        die(f"Project file not found: {config_path}")
    try:
        with open(config_path, encoding="utf-8") as f:
            cfg = json.load(f)
    except json.JSONDecodeError as e:
        die(f"Your project.json has a JSON mistake: {e}\n"
            "Tip: every line except the last needs a comma, and text needs \"quotes\".")
    if not isinstance(cfg.get("scenes"), list) or not cfg["scenes"]:
        die('project.json needs a "scenes" list with at least one scene.')
    return cfg


def plan_timing(cfg, base_dir, ffprobe):
    """Work out when every scene and dialogue line starts/ends."""
    line_gap = float(cfg.get("line_gap", 0.3))       # pause between lines
    scene_pad = float(cfg.get("scene_pad", 0.9))     # breathing room per scene
    default_line = float(cfg.get("default_line_seconds", 2.5))

    scenes = []
    clock = 0.0
    for i, scene in enumerate(cfg["scenes"], start=1):
        if "image" not in scene:
            die(f'Scene {i} is missing "image".')
        image = resolve(base_dir, scene["image"], f"Scene {i} image")

        lines = []
        cursor = clock + 0.4  # small beat before first line
        for j, line in enumerate(scene.get("lines", []), start=1):
            audio = None
            if line.get("audio"):
                audio = resolve(base_dir, line["audio"],
                                f"Scene {i} line {j} audio")
                dur = audio_duration(ffprobe, audio)
            else:
                dur = float(line.get("duration", default_line))
            lines.append({
                "speaker": line.get("speaker", ""),
                "text": line.get("text", ""),
                "audio": audio,
                "start": cursor,
                "dur": dur,
            })
            cursor += dur + line_gap

        needed = (cursor - line_gap + scene_pad) - clock if lines else 0
        duration = max(float(scene.get("duration", 0)), needed, 1.5)
        scenes.append({
            "image": image,
            "title": scene.get("title", ""),
            "title_color": scene.get("title_color", "yellow"),
            "zoom": scene.get("zoom", "auto"),
            "shake": float(scene.get("shake", cfg.get("shake", 6))),
            "flash": scene.get("flash", cfg.get("flash", True)),
            "start": clock,
            "dur": duration,
            "lines": lines,
        })
        clock += duration

    end_card = cfg.get("end_card") or {}
    end_dur = float(end_card.get("duration", 0)) if end_card.get("text") else 0
    return scenes, clock + end_dur, end_card, end_dur


# ----------------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------------

def title_fontsize(title, width):
    """Shrink long titles so they always fit inside the frame."""
    size = int(width * 0.068)
    while size > 30 and len(title) * size * 0.62 > width * 0.92:
        size -= 4
    return size


def build_and_render(cfg, config_path, output_path):
    ffmpeg, ffprobe = find_ffmpeg()
    base_dir = os.path.dirname(os.path.abspath(config_path))
    width = int(cfg.get("width", 1080))
    height = int(cfg.get("height", 1920))
    fps = int(cfg.get("fps", 30))
    font = find_font(cfg.get("font"))
    font_esc = esc_filter_path(os.path.abspath(font))

    scenes, total, end_card, end_dur = plan_timing(cfg, base_dir, ffprobe)
    print(f"Project: {cfg.get('title', 'Untitled Short')}")
    print(f"Scenes: {len(scenes)}   Length: {total:.1f}s   Size: {width}x{height} @ {fps}fps")

    music = None
    if cfg.get("music"):
        music = resolve(base_dir, cfg["music"], "Background music")
    music_volume = float(cfg.get("music_volume", 0.18))
    dialogue_volume = float(cfg.get("dialogue_volume", 1.2))

    with tempfile.TemporaryDirectory(prefix="shorts-maker-") as tmp:
        def text_file(name, content):
            path = os.path.join(tmp, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            return esc_filter_path(path)

        inputs = []
        filters = []
        big_w, big_h = int(width * 1.25), int(height * 1.25)

        def scene_filter(index, image, dur, zoom, shake, flash, extra=""):
            inputs.extend(["-loop", "1", "-t", f"{dur:.2f}", "-i", image])
            frames = max(1, int(dur * fps))
            if zoom == "in":
                z = f"min(1+0.14*on/{frames},1.14)"
            elif zoom == "out":
                z = f"max(1.14-0.14*on/{frames},1.0)"
            else:  # auto: alternate
                z = (f"min(1+0.14*on/{frames},1.14)" if index % 2 == 0
                     else f"max(1.14-0.14*on/{frames},1.0)")
            shake_x = f"+sin(on*1.9)*{shake:g}" if shake else ""
            shake_y = f"+cos(on*2.3)*{shake:g}" if shake else ""
            flash_fx = ("eq=brightness='if(lt(t,0.12),0.35,0)':eval=frame,"
                        if flash else "")
            filters.append(
                f"[{index}:v]scale={big_w}:{big_h}:force_original_aspect_ratio=increase,"
                f"crop={big_w}:{big_h},"
                f"zoompan=z='{z}':x='iw/2-(iw/zoom/2){shake_x}':"
                f"y='ih/2-(ih/zoom/2){shake_y}':d={frames}:s={width}x{height}:fps={fps},"
                f"{flash_fx}{extra}"
                f"trim=duration={dur:.2f},setpts=PTS-STARTPTS[v{index}]"
            )

        for i, scene in enumerate(scenes):
            extra = ""
            if scene["title"]:
                tf = text_file(f"title{i}.txt", scene["title"])
                size = title_fontsize(scene["title"], width)
                extra = (
                    f"drawtext=fontfile={font_esc}:textfile={tf}:fontsize={size}:"
                    f"fontcolor={scene['title_color']}:borderw=5:bordercolor=black:"
                    f"x=(w-text_w)/2:y={int(height * 0.055)}:"
                    f"box=1:boxcolor=black@0.45:boxborderw=18,"
                )
            scene_filter(i, scene["image"], scene["dur"], scene["zoom"],
                         scene["shake"], scene["flash"], extra)

        video_parts = len(scenes)
        if end_dur:
            idx = len(scenes)
            image = (resolve(base_dir, end_card["image"], "End card image")
                     if end_card.get("image") else scenes[-1]["image"])
            main = text_file("end-main.txt",
                             "\n".join(textwrap.wrap(end_card["text"], 16)))
            extra = (
                "eq=brightness=-0.38:saturation=0.8,"
                f"drawtext=fontfile={font_esc}:textfile={main}:"
                f"fontsize={int(width * 0.089)}:line_spacing=10:fontcolor=yellow:"
                f"borderw=6:bordercolor=black:x=(w-text_w)/2:y={int(height * 0.32)},"
            )
            if end_card.get("subtext"):
                sub = text_file("end-sub.txt", end_card["subtext"])
                extra += (
                    f"drawtext=fontfile={font_esc}:textfile={sub}:"
                    f"fontsize={int(width * 0.059)}:fontcolor=white:"
                    f"borderw=5:bordercolor=black:x=(w-text_w)/2:"
                    f"y={int(height * 0.52)}:box=1:boxcolor=red@0.75:boxborderw=20,"
                )
            scene_filter(idx, image, end_dur, "in", 0, False, extra)
            video_parts += 1

        filters.append(
            "".join(f"[v{i}]" for i in range(video_parts))
            + f"concat=n={video_parts}:v=1:a=0[vc]"
        )

        # Burned-in subtitles, timed to each dialogue line
        sub_size = int(width * 0.043)
        sub_filters = []
        n = 0
        for scene in scenes:
            for line in scene["lines"]:
                if not line["text"]:
                    continue
                label = (f"{line['speaker']}: {line['text']}"
                         if line["speaker"] else line["text"])
                wrapped = "\n".join(textwrap.wrap(label, 27))
                tf = text_file(f"sub{n}.txt", wrapped)
                n += 1
                end = line["start"] + line["dur"] + 0.15
                sub_filters.append(
                    f"drawtext=fontfile={font_esc}:textfile={tf}:fontsize={sub_size}:"
                    f"line_spacing=8:fontcolor=white:borderw=4:bordercolor=black:"
                    f"x=(w-text_w)/2:y=h-{int(height * 0.22)}:"
                    f"box=1:boxcolor=black@0.55:boxborderw=16:"
                    f"enable='between(t,{line['start']:.2f},{end:.2f})'"
                )
        if sub_filters:
            filters.append("[vc]" + ",".join(sub_filters) + "[vout]")
        else:
            filters.append("[vc]null[vout]")

        # Audio: music (looped, low) + dialogue lines at their start times
        audio_inputs = []
        audio_filters = []
        mix_labels = []
        next_input = video_parts

        if music:
            audio_inputs.extend(["-stream_loop", "-1", "-t", f"{total:.2f}",
                                 "-i", music])
            fade_start = max(0.0, total - 1.5)
            audio_filters.append(
                f"[{next_input}:a]volume={music_volume:g},"
                f"afade=t=out:st={fade_start:.2f}:d=1.5[music]"
            )
            mix_labels.append("[music]")
            next_input += 1

        line_no = 0
        for scene in scenes:
            for line in scene["lines"]:
                if not line["audio"]:
                    continue
                audio_inputs.extend(["-i", line["audio"]])
                audio_filters.append(
                    f"[{next_input}:a]adelay={int(line['start'] * 1000)}:all=1,"
                    f"volume={dialogue_volume:g}[d{line_no}]"
                )
                mix_labels.append(f"[d{line_no}]")
                line_no += 1
                next_input += 1

        if mix_labels:
            loud = "loudnorm=I=-14:TP=-1.5:LRA=11" if cfg.get("loudnorm", True) else "anull"
            audio_filters.append(
                "".join(mix_labels)
                + f"amix=inputs={len(mix_labels)}:normalize=0,{loud}[aout]"
            )
        else:
            # No audio supplied at all: silent track so players are happy
            audio_inputs.extend(["-f", "lavfi", "-t", f"{total:.2f}",
                                 "-i", "anullsrc=r=44100:cl=stereo"])
            audio_filters.append(f"[{next_input}:a]anull[aout]")

        filters.extend(audio_filters)

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        cmd = [
            ffmpeg, "-y", *inputs, *audio_inputs,
            "-filter_complex", ";".join(filters),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", cfg.get("preset", "veryfast"),
            "-crf", str(cfg.get("crf", 20)), "-pix_fmt", "yuv420p",
            "-r", str(fps), "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", "-t", f"{total:.2f}", output_path,
        ]
        print("Rendering... (a 60s Short can take a few minutes on a phone)")
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(result.stderr[-2500:], file=sys.stderr)
            die("FFmpeg could not render the video. The message above "
                "usually points at the problem file.")

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"\nDone! {output_path}  ({total:.1f}s, {size_mb:.1f} MB)")
    print("Upload it to YouTube Shorts with your title, description and pinned comment.")


# ----------------------------------------------------------------------------
# Starter project generator
# ----------------------------------------------------------------------------

STARTER = {
    "title": "My First Short",
    "output": "my-first-short.mp4",
    "music": "",
    "music_volume": 0.18,
    "scenes": [
        {
            "image": "images/scene1.jpg",
            "title": "HOOK TEXT HERE!",
            "title_color": "yellow",
            "lines": [
                {"speaker": "Aarav", "text": "Bhaiyo, kuch bada hone wala hai!",
                 "audio": "", "duration": 2.5},
                {"speaker": "Rahul", "text": "Kya hua? Jaldi batao!",
                 "audio": "", "duration": 2.5},
            ],
        },
        {
            "image": "images/scene2.jpg",
            "title": "LEVEL 1",
            "title_color": "cyan",
            "lines": [
                {"speaker": "Priya", "text": "Dekho, woh aa gaya!",
                 "audio": "", "duration": 2.5},
            ],
        },
    ],
    "end_card": {
        "text": "AAGE KYA HOGA?",
        "subtext": "PART 2 COMING SOON",
        "duration": 3.0,
    },
}


def init_project(folder):
    if os.path.exists(os.path.join(folder, "project.json")):
        die(f"{folder}/project.json already exists - not overwriting it.")
    os.makedirs(os.path.join(folder, "images"), exist_ok=True)
    os.makedirs(os.path.join(folder, "audio"), exist_ok=True)
    with open(os.path.join(folder, "project.json"), "w", encoding="utf-8") as f:
        json.dump(STARTER, f, indent=2, ensure_ascii=False)
    print(f"Created {folder}/project.json")
    print("Next steps:")
    print(f"  1. Put your scene images in {folder}/images/ (scene1.jpg, scene2.jpg, ...)")
    print("  2. Edit project.json - titles, dialogue, audio files")
    print(f"  3. Run:  python shorts_maker.py {folder}/project.json")


# ----------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        prog="shorts_maker.py",
        description="Turn scene images + dialogue into a vertical YouTube Short "
                    "(1080x1920, zoom/shake/flash, titles, subtitles, music).",
        epilog="Examples:\n"
               "  python shorts_maker.py example/project.json\n"
               "  python shorts_maker.py my-video/project.json -o final.mp4\n"
               "  python shorts_maker.py init my-new-video",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("project",
                        help="path to project.json, or 'init' to create a starter project")
    parser.add_argument("folder", nargs="?",
                        help="folder name when using 'init'")
    parser.add_argument("-o", "--output",
                        help="output MP4 path (default: 'output' in project.json, "
                             "or output.mp4 next to it)")
    parser.add_argument("--version", action="version", version=f"Shorts Maker {VERSION}")
    args = parser.parse_args()

    if args.project == "init":
        init_project(args.folder or "my-short")
        return

    cfg = load_project(args.project)
    if args.output:
        output = args.output
    elif cfg.get("output"):
        output = os.path.join(os.path.dirname(os.path.abspath(args.project)),
                              cfg["output"])
    else:
        output = os.path.join(os.path.dirname(os.path.abspath(args.project)),
                              "output.mp4")
    build_and_render(cfg, args.project, output)


if __name__ == "__main__":
    main()
