---
name: signature-effects
description: Add one of the 56 "signature" talking-head effects (orbit, spotlight, glass widgets, fire word, knockout text, confetti slam...) from the separately installed effects skill. Use only for the owner's personal posts when they ask for one of those named effects.
---

# Signature effects add-on (optional, personal use only)

These effects come from a third-party skill (`Vibha-Ramprakash/claude-video-effects`) installed at
`~/.claude/skills/effects`. Its licence is **PolyForm Noncommercial**: fine for the owner's personal posts,
not for business or paid work, and its code must **never** be copied into this repository.

1. Check it's installed: `test -f ~/.claude/skills/effects/SKILL.md`. If not, and the owner wants it:
   `bash scripts/install-effects-skill.sh` (clones it from its original source and shows the licence).
2. Read `~/.claude/skills/effects/SKILL.md` and follow its own setup and instructions.
3. Order of work: finish the edit with this studio **without captions** (set `"captions": null`) and render it;
   apply the signature effect to that render; then, if captions are needed, run a second plan whose only
   segment is the effected video with captions on (captions can be transcribed from it).
4. Run `./studio.sh qc` on the final file: re-encodes can shift loudness, so re-master if it fails
   (render a one-segment plan of the file: the engine masters to -14 LUFS).

## What works (learned on real footage)
- Effects that sit **behind the head** (`backdrop-word`, `knockout-text`, `confetti-slam`, `led-sign`, the
  `phone-fan` headline) need clear sky above the person. In a close selfie with the face high in frame the
  words get hidden: use motion effects there instead (`dot-reveal`, `spotlight`, `lean-in`, `orbit`,
  `phone-fan` with `"text": " "`, `logo-pop`) and add the words in the studio pass, on boxes, over the chest.
- For app or product screens, crop the phone screen out of store screenshots (no frame, no headline, rounded
  corners as PNG alpha) and pass the folder as `images` to `orbit`, `phone-fan` or `carousel-spin`.
- Base render: one long segment, graded, no titles, no fades. Effects pass. Then the studio pass on top:
  titles (avoid the `words` animation with `box`: unrevealed words show as empty boxes), music, sound
  effects on each effect's start, fade out, mastering.
- Time effects to the music's bars (`studio music` prints them), so every effect change lands on a beat.
