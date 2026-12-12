# Video Editing Studio

An in-repo video team. You say *"edit my video"*; Claude, working from this repo's playbook (`CLAUDE.md`)
and skills, plans the edit and renders a finished, post-ready video for Instagram and Facebook with this
engine. It handles cuts, reframing, motion, titles, captions, voiceover, music, sound effects, colour and
mastering.

Built only on open-source tools with permissive licences: **ffmpeg**, **OpenCV** (YuNet face detection),
**faster-whisper** (speech to text), **Piper** (offline voices), **NumPy**, **Pillow**, and open-licensed fonts.

![Demo: face-tracked vertical reframe, punch-in, blurred fill for landscape b-roll, whip and zoom transitions, Ken Burns, hook title with highlight, word-by-word captions, lower third, big-number punch, CTA that moved itself off the face](docs/images/demo-reel.jpg)

## What it can do
| | |
|---|---|
| **Cutting** | timeline of clips and photos, in/out points, speed (0.1-8x, pitch preserved), reverse, 30 transitions, **auto-cut** of pauses and um/uh |
| **Framing & motion** | 9:16 / 4:5 / 1:1 / 16:9 from any footage; **face-tracked reframe** with a smooth "virtual camera operator"; blurred fill; punch-ins (hard or eased); Ken Burns, pans, drift, handheld shake |
| **Titles** | 10 styles (hook, headline, lower third, label, kinetic, CTA, big number, quote, chapter...) x 11 animations (pop, punch, typewriter, word-by-word, slides...); keyword highlight; **automatically kept off faces and captions** |
| **Captions** | transcribed locally with word timing; follow every cut and speed change; 6 styles (bold-pop, karaoke, boxed, neon, clean, minimal); filler words removed; `.srt` exported |
| **Sound** | dialogue clean-up chain, voiceover tracks, music with **sidechain ducking** under speech, 19 built-in sound effects (synthesised, licence-free), **two-pass loudness mastering to -14 LUFS / -1 dBTP** |
| **Colour** | 13 grades (cinematic, warm, golden, moody, punchy, film, vintage, bright, pastel, bw, noir...), any `.cube` LUT, vignette, grain, sharpen, letterbox, fades |
| **Analysis** | transcripts, silence and scene detection, **beat/tempo detection** for cutting on the beat |
| **Delivery** | H.264/AAC social spec, QC report (loudness, peaks, black frames, format), contact sheets, **cover images** with face-aware title placement |
| **Voiceover** | offline TTS voices (Piper), or the ElevenLabs connector when available |
| **Motion design** | `studio motion`: **3D phone mockups** (perspective, shadow, adaptive motion blur, screen swaps, scrolling captures, screen recordings, tap ripples), **kinetic type** (mask reveals, accent words, pills), logo end cards, light leaks, camera shake, zoom-blur punches |
| **App promos** | `studio promo brief.json`: hook, three features in 3D phones, outro and end card, original music cut to the bars and full sound design, in one command |
| **Multicam** | `studio multicam take.mp4`: one take into a cut between virtual camera angles (wide, medium, close-up, extreme close-up, thirds, dutch, push-in, mirror) on phrase ends or beats, with continuous sound; an **angle sheet**; or real / AI-generated angle files cut by timestamp |
| **Music** | `studio music`: original lofi / dreamy / upbeat beds at any tempo with a filtered-intro drop; prints beat and bar times |
| **Director's review** | `studio review`: scores a render against pro short-form standards (hook text at frame 0, bold short type, product in a device, motion every bar, cuts on beats, a sound on every cut, loudness, ending) and blocks delivery below 85 |

![Demo: voiceover-driven 4:5 post with boxed captions transcribed from the voice, beat-synced cuts, whip/slide/flash transitions](docs/images/demo-voiceover.jpg)

## Quick start
```bash
bash scripts/setup.sh --full      # ffmpeg check, Python env, captions + voices
./studio.sh doctor                # everything green?
./studio.sh new my-first-reel     # creates projects/my-first-reel/{raw,out,brief.md,plan.json}
# put footage in projects/my-first-reel/raw/, edit plan.json (docs/PLAN.md), then:
./studio.sh render projects/my-first-reel/plan.json --draft
./studio.sh render projects/my-first-reel/plan.json
./studio.sh review projects/my-first-reel/out/final.mp4 --plan projects/my-first-reel/plan.json
./studio.sh qc projects/my-first-reel/out/final.mp4
```
Or just open the repo with Claude Code and say: *"Here's my clip, make it a reel."*

A minimal plan:
```json
{
  "format": "reel",
  "sources": {"a": "raw/talk.mp4"},
  "timeline": [
    {"src": "a", "in": 0.4, "out": 4.2, "fit": "track"},
    {"src": "a", "in": 5.0, "out": 9.1, "fit": "track", "zoom": 1.2}
  ],
  "titles": [{"text": "Stop scrolling", "start": 0, "end": 2, "style": "hook", "pos": "top"}],
  "captions": {"source": "dialogue", "style": "bold-pop"},
  "grade": "warm"
}
```

## Layout
```
CLAUDE.md               the agency playbook (how Claude runs a job)
.claude/skills/         edit-video · voiceover-video · social-pack · signature-effects
docs/PLAN.md            edit plan reference + all commands
docs/craft/             editing, sound, look (colour/type/captions/safe zones), social posting
studio/                 the engine (Python)
templates/              starting plans for talking-head, slideshow, voiceover videos; brief template
brand/brand.json        your colours, fonts, handle, tone
projects/               your work (git-ignored: footage and renders never get committed)
tests/                  pytest suite, including real end-to-end renders
```

## Privacy
This repository is public. `projects/`, renders, audio and video files are git-ignored so personal footage
stays on your machine.

## Optional add-on
`scripts/install-effects-skill.sh` installs a separate third-party skill with 56 signature talking-head effects.
It is licensed for **personal, non-commercial use only** and is not part of this project.

## Licences
Engine code: MIT (see `LICENSE`). Fonts in `assets/fonts/` (incl. Manrope) are under the SIL Open Font License or Apache 2.0
(licence files alongside). `models/selfie_segmenter.tflite` is Google's MediaPipe selfie segmenter (Apache-2.0).
`models/face_detection_yunet_2023mar.onnx` is from OpenCV Zoo (MIT,
`models/LICENSE-yunet.txt`). `tests/fixtures/astronaut.jpg` is a public-domain NASA photo (via scikit-image).
Sound effects (`studio/sfx.py`) and music beds (`studio/music.py`) are synthesised from scratch, so no sample
or track licences apply.
