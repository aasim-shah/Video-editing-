---
name: app-promo
description: Make a professional promo or build-in-public reel for an app, website, product or side project - 3D phone mockups, kinetic type, brand colours, music cut to the bars, logo end card. Use when the owner mentions their app or project (e.g. CloudWink) and wants a video, launch reel, teaser, demo or "show what I'm building". For web apps and SaaS, see docs/craft/motion.md "Web apps and SaaS" (3D browser windows, UI callouts, brand wipes).
---

# App / product promo reel

The agency formula is in `docs/craft/motion.md`. `studio promo` builds it from a short brief in one command;
your job is the creative: the hook, the three feature lines, the screens and the brand.

## 1. Gather (from the owner and their repo, not from guesses)
- **Brand**: primary colour, background, accent glows, font, logo/icon. Look in the app repo: design kit, theme
  tokens (`--primary`), `assets/brand`, store assets. Ask only if none exist.
- **Screens**: App Store screenshots (`store-assets/...`), a design kit, or a screen recording from the owner.
  Crop the phone screen out of framed screenshots (no device frame, no headline, rounded corners as PNG alpha).
  A long scrolling capture works with `"scroll": true`; a screen recording (.mp4/.mov) plays inside the phone.
- **On camera**: if the owner sent footage of themselves, use it for the hook and the outro (`selfie`).
- Never use the app repo's secrets, `.env` or credentials; never commit its assets to the public studio repo
  (they stay in the git-ignored `projects/`).

## 2. Write the brief (`projects/<name>/brief.promo.json`, see the docstring in `studio/promo.py`)
- Hook: the **problem**, as a question or tension, 2-4 words per line, one accent word (e.g. "Where do all /
  my photos / actually live?"). Not the product name.
- Three features, each two short lines that state a benefit, not a feature list ("Share a link. / Set the rules.").
- Outro: the personal line ("so I'm / building it.") or a CTA. Tagline for the end card.
- Music: `lofi` (personal, build-in-public), `dreamy` (reflective), `upbeat` (launch). 96 BPM = 10 s in 4 bars.

## 3. Build and review
```bash
./studio.sh promo projects/<name>/brief.promo.json      # scenes, music, sound design, render, review
./studio.sh sheet projects/<name>/out/final.mp4 --at 0.05,1.5,2.3,3.4,4.0,6.0,7.0,8.1,9.0,9.7
```
LOOK at the sheet. To fine-tune, edit `scenes/*.json` or `plan.json` (taps, timings, angles, text) and
re-render with `--skip-build`. The review must PASS; then `social-pack` and deliver.

## 4. Taste checks the review can't make
- The phone never covers the headline; headline lines are balanced (similar lengths).
- Feature lines change when the screen changes, never before.
- The end card holds at least 0.8 s with the logo fully settled.
- Text is never cut mid-reveal at a cut point (sheet frames 0.1 s before each cut).
