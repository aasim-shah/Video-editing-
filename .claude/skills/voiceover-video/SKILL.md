---
name: voiceover-video
description: Make a faceless or narrated video from a topic, script or idea - write the script, generate the voiceover, cut b-roll/photos to it with captions and music. Use when the owner wants a voiceover, narration, an explainer, or a video without filming themselves.
---

# Script -> voice -> edit

## 1. Script (you write it)
- Hook line first (see docs/craft/social.md hooks). One idea per sentence. 150-170 words per minute:
  a 30 s reel is ~75-85 words.
- Write for the ear: contractions, short words, no lists of numbers. End with a button line or CTA.
- Show the owner the script in the chat before generating if the topic is personal or opinionated;
  otherwise go ahead.

## 2. Voice
Option A, best quality: if the ElevenLabs connector is available in the session, use it
(`creative_list_voices` to pick a voice, then `creative_generate_speech`). It spends the owner's credits:
generate once, don't retry-loop. Download the result into `raw/vo.mp3`.

Option B, always available, offline and free:
```bash
./studio.sh tts --list
./studio.sh tts --text-file script.txt --voice en_US-ryan-high --out raw/vo.wav
```
Good picks: `en_US-ryan-high` (warm male narrator), `en_US-lessac-medium` (clear female), `en_US-hfc_female-medium`
(energetic). `--speed 1.08` for social pacing.

Option C: the owner records themselves on their phone (most authentic). Clean it with the engine's dialogue chain.

## 3. Edit to the voice
- `./studio.sh transcribe raw/vo.wav` -> sentence timestamps. One shot per sentence or idea; change shot on
  sentence starts.
- Use the owner's photos/clips, or ask for them. Stills: `motion` kenburns/pan. Landscape clips: `fit: "blur"`.
- `"voiceover": {"file": "vo", "start": 0.2}`, `"captions": {"source": "voiceover", "style": "boxed"}`.
- Music bed at -18 dB with ducking. Timeline length = voiceover length + ~0.8 s.
- Start from `templates/plan.voiceover.json`. Then the review loop and QC from `edit-video`.
