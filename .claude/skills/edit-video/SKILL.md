---
name: edit-video
description: Edit the owner's footage into a finished, post-ready social video (Reels, feed, stories). Use when they say "edit my video", send clips or photos, or ask for cuts, captions, music, effects, colour grading or a reel.
---

# Edit a video, end to end

Follow CLAUDE.md's job flow. This is the hands-on checklist.

## 0. Set up (once per environment)
`./studio.sh doctor` - if anything required is missing: `bash scripts/setup.sh --full`.

## 1. Project + brief
- `./studio.sh new <short-name>` and copy the owner's files into `projects/<name>/raw/`.
- Fill `brief.md` from what they said. Defaults when unsaid: Reel 9:16, 20-45 s, energetic but clean, captions on,
  CTA "follow for more" only if it fits.

## 2. Log the footage
```bash
./studio.sh probe raw/clip.mp4
./studio.sh transcribe raw/clip.mp4          # read every line with its timestamps
./studio.sh sheet raw/clip.mp4 --count 12    # LOOK at the image
./studio.sh beats raw/music.mp3              # if there's music
```
Write a short log in `brief.md`: the strongest lines (hook candidates), retakes to drop, good b-roll moments.

## 3. Rough cut
- Talking footage: `./studio.sh autocut raw/clip.mp4 --src a` gives timeline entries with pauses and fillers
  removed. Then delete whole segments that are off-message, duplicated (keep the last good take) or weak.
- Re-order for story: **hook first**. It's fine to open with a line from the middle.
- Montage: segment lengths on the beat grid (1, 2 or 4 beats), big moments on downbeats.

## 4. Polish (`plan.json`, see docs/PLAN.md)
- Vertical from landscape: `fit: "track"` (person) or `fit: "blur"` (scene, screen, product).
- Talking head: alternate `zoom` 1.0 / 1.15-1.25 between jump cuts; `punch` 1.3 on punchlines.
- Hook title in the first frame (`style: hook`, `anim: pop` or `words`, highlight 1-2 words, `pos: top`).
- Captions: `{"source": "dialogue", "style": "bold-pop"}` (or `voiceover`).
- Grade: pick by mood (docs/craft/look.md). Finish: `vignette` 0.15-0.25.
- Music: `gain_db` -18 with ducking under speech; montage -8 without ducking.
- SFX: a `pop` on title appearances, `whoosh` on whip transitions, `impact` on reveals. Sparingly.

## 5. Review loop (never skip)
```bash
./studio.sh validate plan.json
./studio.sh render plan.json --draft
./studio.sh sheet out/final_draft.mp4 --at <hook>,<each cut +0.2>,<end -0.5>
```
Look at the sheet. Fix anything that breaks the standards in CLAUDE.md. Repeat until it's right.

## 6. Final
```bash
./studio.sh render plan.json
./studio.sh qc out/final.mp4        # must be ok: true
```
Then run the `social-pack` skill (cover + post copy) and deliver.
