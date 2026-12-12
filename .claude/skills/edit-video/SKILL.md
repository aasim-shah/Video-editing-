---
name: edit-video
description: Edit the owner's footage into a finished, post-ready social video (Reels, feed, stories) at professional standard. Use when they say "edit my video", send clips or photos, or ask for cuts, captions, music, effects, colour grading or a reel. For app/product/project promos use the app-promo skill.
---

# Edit a video like a professional editor

The owner judges the result against reels made by pro editors. "It works" is not the bar; **"it looks designed"**
is. Work in passes, like an agency: never jump to rendering. Read `docs/craft/*.md` first if you haven't this
session. Nothing is delivered until `studio review` passes.

## 0. Set up
`./studio.sh doctor`; if anything is missing, `bash scripts/setup.sh --full`.

## 1. Brief (decide before touching footage)
`./studio.sh new <name>`, copy files into `projects/<name>/raw/`, fill `brief.md`:
- **One sentence**: what should a viewer feel or know after 10 seconds?
- **Hook**: the problem/question/claim that will be on screen at frame 0, 2-4 words per line.
- **Shape**: length (7-15 s for a vibe/teaser, 20-45 s for talking), music mood and BPM, brand colours/font.
- Is it a promo for an app, product or project? Then use the `app-promo` skill instead.

## 2. Log the footage (look and listen, don't guess)
`probe` (HDR? fps? audio?), `transcribe`, `sheet --count 12` (LOOK at it), `beats` on any music.
Note: best moments with times, usable expressions/gestures, weak or shaky bits, background noise.

## 3. Story cut (pass 1)
Order for story: hook, then tension or problem, then payoff, then button (end card or punchline). Talking:
`autocut` then delete the weak segments; open on the strongest line even if it's from the middle.

## 4. Rhythm (pass 2)
Pick or make the music first (`studio music ... --bpm 96 --drop <bar>` prints bars). Snap every cut to a beat,
big changes on bars (96 BPM: 1 bar = 2.5 s). No shot over ~2.5 s; nothing static over 1.5 s.

## 5. Motion (pass 3): every bar gets a designed moment
Push-ins, punch-ins (`zoom` 1.15-1.3 on emphasis), speed changes, whips with motion blur. For designed shots,
build `studio motion` scenes (3D phone, kinetic type, logo, light leak, shake on impacts; templates in
`templates/scene.*.json`). Optional face-tracking signature effects: `signature-effects` skill (personal use only).

## 6. Type (pass 4)
Hook text on frame 0. Heavy weight (700+), at least 3.5% of frame height, 2-4 words per line, one accent word
in the brand colour. Over busy footage, put lines on solid pills. Captions for speech (`bold-pop`). Keep the top
14% and bottom 20% clear, never cover the face.

## 7. Sound (pass 5)
Every visual change gets a sound: whoosh (moves), swipe (screen/slide), impact (drop), pop/bubble (logo or
sticker), tap (UI taps), riser into the drop. Music under speech -18 dB with ducking; montage -6 to -8 dB.

## 8. Colour (pass 6)
iPhone HDR is tone-mapped automatically. Grade by mood (`docs/craft/look.md`); keep skin natural; UI and logos
ungraded (`"grade": "none"` on those segments).

## 9. Review (pass 7, hard gate)
```bash
./studio.sh render plan.json --draft
./studio.sh sheet out/final_draft.mp4 --at <hook>,<each cut +0.2>,<end -0.5>    # LOOK at every frame
./studio.sh render plan.json
./studio.sh review out/final.mp4 --plan plan.json                                # must PASS (85+, no blockers)
./studio.sh qc out/final.mp4
```
Fix every blocker and every fix the review lists, then re-render. Also check the "by eye" list yourself on the
contact sheet: text over faces, cut-off words, empty boxes, half-revealed text at cut points, colour jumps.

## 10. Deliver
`social-pack` skill (cover + caption + hashtags). Tell the owner in 4-6 lines what you did, the review score,
and 1-2 alternatives. Be honest about limits (you can't hear: ask them to listen once).
