# Animated History Studio (Phone / AntiGem version)
Based on Animated History Docs Guide: Claude Code + HyperFrames + Kokoro + Gemini images + FFmpeg + Whisper.
Phone rule: start with 3-5 minute videos, 720p/1080p. 10-20 min renders are heavy on a phone - split in parts.

## Already set up for Karan
- Claude Code in AntiGem via NaraRouter (agnes-2.5-flash)
- Pipeline in ../video-pipeline (Gemini scenes -> HyperFrames -> Whisper subs -> FFmpeg)
- Kokoro Hindi/English TTS, Whisper base model

## Workflow
1. Topic: one hook question, map place, twist. Title under 60 chars.
2. Script: hook -> story -> payoff, short spoken sentences, sources list.
3. Images: one consistent style, no text in images, Gemini free tier, save in images/
4. Voice: Kokoro (bm_george documentary / Hindi voice), listen fully before render.
5. Build: HyperFrames scenes timed to narration, storyboard first, then render.
6. Review: notes with timestamps, fact-check names/dates/numbers.
7. Publish: thumbnail 2-3 words, chapters, pinned debate question, 3 Shorts cut from best moments.

## Prompts for Claude Code in AntiGem
- Topic: "Give me 15 animated history ideas, one-line hook, place+year, title under 60 chars, rank by surprise"
- Script: "Write a 4-minute narration script on [topic], hook question first, short sentences, sources at end"
- Images: "List pictures this script needs in one consistent style, no text in images, checklist for Gemini"
- Build: "Use ../video-pipeline to build this film, storyboard first, wait for my notes, then render 1080p"
