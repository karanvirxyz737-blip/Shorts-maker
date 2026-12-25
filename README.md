# Shorts Maker 🎬

Turn scene images + dialogue into a vertical YouTube Short — with zoom, screen shake, impact flash, big title text, burned-in subtitles, dialogue audio and background music.

**Free forever.** One Python file + FFmpeg. No pip installs, no watermark, no limits. Made for TownVerse Hindi style Roblox story Shorts, but works for any channel.

## What it makes

- 1080×1920 (9:16) MP4, 30fps, ready for YouTube Shorts
- Each scene slowly zooms in/out, shakes on impacts, flashes on cuts
- Big bold title at the top of every scene (e.g. `LEVEL 1`, `TSUNAMI AA GAYA!`)
- Subtitles with speaker names, timed to each dialogue line
- Your voice files per line + background music mixed low underneath
- Loudness normalised to YouTube level (-14 LUFS)
- Optional cliffhanger end card (`PART 2 COMING SOON`)

---

## Setup on Android (AntiGem)

1. Install **AntiGem** and open its Linux terminal.
2. Install FFmpeg, Python and a font (one time only):

   ```bash
   pkg update
   pkg install ffmpeg python ttf-dejavu git
   ```

3. Download this tool:

   ```bash
   git clone https://github.com/karanvirxyz737-blip/shorts-maker.git
   cd shorts-maker
   ```

4. Test it with the ready-made example:

   ```bash
   python shorts_maker.py example/project.json
   ```

   You should get `example/example-short.mp4` — a 23-second tsunami Short. Play it to confirm everything works.

> Rendering on a phone takes a few minutes for a 60-second Short. Keep the phone plugged in and don't close AntiGem while it renders.

## Setup on Windows / Mac / Linux

1. Install [Python 3](https://www.python.org/downloads/) and FFmpeg:
   - Windows: `winget install Gyan.FFmpeg`
   - Mac: `brew install ffmpeg`
   - Ubuntu/Debian: `sudo apt install ffmpeg fonts-dejavu-core`
2. Clone or download this repo, then:

   ```bash
   python shorts_maker.py example/project.json
   ```

---

## Make your own Short (step by step)

1. Create a starter project:

   ```bash
   python shorts_maker.py init my-video
   ```

2. Put your scene images in `my-video/images/` — vertical 9:16 images look best (720×1280 or bigger). Generate them with any AI image tool, keeping your characters identical in every scene.
3. (Optional) Record or generate one voice file per dialogue line and put them in `my-video/audio/` (mp3 or wav).
4. (Optional) Add a background music file.
5. Edit `my-video/project.json` (format below).
6. Render:

   ```bash
   python shorts_maker.py my-video/project.json
   ```

7. Upload the MP4 to YouTube Shorts with your title, description, hashtags and pinned comment.

## project.json format

```json
{
  "title": "Elemental Tsunami vs Aarav Ka Bunker",
  "output": "tsunami-short.mp4",
  "music": "audio/music.mp3",
  "music_volume": 0.18,
  "scenes": [
    {
      "image": "images/scene1.jpg",
      "title": "TSUNAMI AA GAYA!",
      "title_color": "yellow",
      "lines": [
        {"speaker": "Aarav", "text": "Bhaiyo, tsunami aa gaya! Bhaago!",
         "audio": "audio/aarav1.mp3"},
        {"speaker": "Rahul", "text": "Mummy! Poora samundar aa raha hai!",
         "audio": "audio/rahul1.mp3"}
      ]
    },
    {
      "image": "images/scene2.jpg",
      "title": "LEVEL 1  WATER",
      "title_color": "cyan",
      "shake": 10,
      "lines": [
        {"speaker": "Priya", "text": "Darwaza band karo, jaldi!", "duration": 2.5}
      ]
    }
  ],
  "end_card": {
    "text": "BUNKER BACHEGA YA NAHI?",
    "subtext": "PART 2 COMING SOON",
    "duration": 3.0
  }
}
```

### Field guide

| Field | Meaning |
|---|---|
| `title` | Name of your video (just for your reference) |
| `output` | Output MP4 file name |
| `music` | Background music file, or `""` for none. It loops automatically |
| `music_volume` | 0.1–0.25 is good under dialogue |
| `scenes[].image` | Scene image (jpg/png/webp) |
| `scenes[].title` | Big text at the top. Keep it short and loud! |
| `scenes[].title_color` | `yellow`, `cyan`, `orange`, `red`, `white`, `violet`, ... |
| `scenes[].shake` | Screen shake amount (0 = none, 6 = normal, 10 = big impact) |
| `scenes[].zoom` | `"in"`, `"out"`, or leave out to alternate automatically |
| `scenes[].duration` | Minimum scene length in seconds (optional) |
| `lines[].speaker` | Character name shown in the subtitle |
| `lines[].text` | Subtitle text (Roman Hindi works great) |
| `lines[].audio` | Voice file for this line. Scene timing follows the audio |
| `lines[].duration` | If no audio: how long this line stays on screen |
| `end_card` | Cliffhanger card at the end. Remove it if you don't want one |

Advanced (all optional): `width`, `height`, `fps`, `line_gap`, `scene_pad`, `dialogue_volume`, `flash` (true/false), `loudnorm` (true/false), `font` (path to a .ttf), `crf` (quality, lower = better, default 20), `preset` (`ultrafast` renders quicker on weak phones).

All file paths are relative to the folder containing `project.json`.

---

## Tips for TownVerse Hindi videos

- **Hook in scene 1:** start with the danger already happening + a loud title (`TSUNAMI AA GAYA!`), not with building/setup.
- **Escalate:** LEVEL 1, LEVEL 2, LEVEL 3... each scene bigger than the last. Change `title_color` per level.
- **Same characters every scene:** Aarav (black hair, blue hoodie), Rahul (brown hair, red jacket), Priya (long brown hair, pink hoodie), Sameer (blond hair, green shirt). Reuse the same character reference images when generating scenes.
- **Short lines:** one idea per line, everyday Roman Hindi, a funny panic line from Rahul in every video.
- **Cliffhanger ending:** always end on a question + `PART 2 COMING SOON`, and pin a comment asking viewers to comment `PART 2`.
- **Length:** 45–60 seconds is the sweet spot. About 6 scenes × 3 lines.
- **Music:** use only music you have rights to (YouTube Audio Library is safest). Keep `music_volume` low so dialogue stays clear.

## Troubleshooting

- **"FFmpeg was not found"** — run the install command for your device shown in the error.
- **"No bold font found"** — AntiGem/Termux: `pkg install ttf-dejavu`.
- **JSON mistake** — every line except the last needs a comma; text needs `"quotes"`. The error message tells you the line number.
- **Render is slow on phone** — add `"preset": "ultrafast"` and `"crf": 23` to project.json.
- **Subtitle/title cut off** — keep titles short; subtitles wrap automatically.

## Licence

MIT — free to use, change and share. Videos you make are 100% yours.
