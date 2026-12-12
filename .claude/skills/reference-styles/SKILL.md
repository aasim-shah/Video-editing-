---
name: reference-styles
description: Copy the style of a reel the owner likes, or turn a set of reference reels into a reusable style. Use when the owner sends Instagram/TikTok/YouTube links or video files and says "make it like this", "edit like this creator", "review these videos" or "make these into a skill".
---

# Reference reels -> a style we can reproduce

## 1. Get the actual video (the page is not enough)
- Instagram, TikTok and YouTube pages can't be played from here; links only give the caption, creator, audio
  name and comments. Fetch them (web-fetch) for that context, then ask the owner to **send the video files**
  (Instagram: share -> download, or a screen recording). Say plainly what you can and can't see.
- Never scrape behind a login or bypass a platform's protections.

## 2. Break each reference down
```bash
./studio.sh ref projects/<name>/raw/ref1.mp4     # pace, motion, sound hits per second, palette, frame grid
```
LOOK at the `.ref.jpg` grid: framing (close-up, medium, cut-out), backgrounds, type (font feel, size, weight,
where it sits, how it animates), graphics (phones, cards, stickers), transitions, colour. Note the numbers:
cuts per second, average shot, big moves per second, audio hits per second, cuts with a hit.

## 3. Write a style card
Add or update a card in `docs/styles/README.md`: what defines it, the numbers, and **how to make it with the
studio** (plan settings, `studio motion` layers, a template). Mark it verified once built from the files.

## 4. Make the owner's version
Use the card: same structure, pace and sound density, the owner's footage, brand and message. Match the numbers
from `studio ref` within ~20%, then `studio review` must PASS. Show a frame sheet next to the reference's.

## 5. Be honest about the limits
- Changing an object in the footage (a different chair, outfit or room) needs generative video AI that isn't
  available here. Offer what is possible: cut the person out and place them on a new backdrop (studio, brand
  colour, a photo of a room), or reshoot.
- Never copy another creator's video, music or assets. Learn the techniques; make it the owner's own.
