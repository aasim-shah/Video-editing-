# Cutting & story

The rules working editors use for short-form social video. Break them on purpose, never by accident.

## Structure of a short (15-60 s)
1. **Hook (0-2 s).** The scroll stops here or never. Open on the most interesting line, image or result,
   not on "Hi guys". Text hook on screen from frame 1 *and* said aloud. Movement in the first frame.
2. **Context (2-5 s).** Why should they care? One line.
3. **Payoff / body.** Deliver the value in beats of 2-5 s. Each beat = one idea, one shot.
4. **Button (last 1-3 s).** End on a punchline, result or CTA. Cut out immediately after. No dead tail.
   Loops are gold: if the last line flows into the first, people rewatch.

## Pacing
- Talking head on Reels: a visual change every **2-4 s** (cut, punch-in, b-roll, text). Under 1.5 s feels frantic
  unless it's a montage.
- Remove every pause over ~0.3 s and every filler (um, uh, "so basically"): `studio autocut`.
- Keep breaths only where they add emphasis.
- Montages: cut on the beat (`studio beats`), change shot every 1, 2 or 4 beats; land big moments on downbeats.
- Speed: a 1.1-1.2x speed-up on rambly talking heads is invisible and tightens everything.

## Types of cut
- **Jump cut**: same framing, time skips. Standard for talking heads. Hide it by alternating framing:
  wide (zoom 1.0) -> tight (zoom 1.15-1.3) -> wide. That's a **punch-in**: `"zoom": 1.2` on every other segment,
  or `punch` inside a segment for emphasis on a key word.
- **Cut on action**: cut in the middle of a movement (a hand raise, a turn); the motion carries the eye across.
- **J-cut**: audio of the next shot starts before the picture (put the next segment's dialogue under b-roll).
  **L-cut**: audio of this shot continues over the next picture. Use voiceover + b-roll for both.
- **Match cut**: same shape/movement/colour in both shots (a spinning wheel -> a spinning coin).
- **Smash cut**: abrupt cut from loud to quiet (or reverse) for comedy or shock; add `impact` or silence.
- **Cutaway / b-roll**: show what is being talked about. Use b-roll to hide jump cuts and add proof.

## Transitions
- 90 % of cuts should be plain **cuts**. Transitions are seasoning.
- `fade`/`dissolve` (0.3-0.6 s): passage of time, soft mood, montages to slow music.
- `whip-*` / `slide-*` / `smooth-*` (0.2-0.3 s) + `whoosh`/`swoosh`: energetic, between topics.
- `flash` (0.15-0.25 s) + `impact`/`hit`: reveals, before/after.
- `zoom-in` (0.3-0.4 s): diving into a detail.
- `fadeblack` (0.5-1 s): chapter break, ending.
- Always put the transition sound effect so its peak lands on the cut point.

## Reframing and motion
- Vertical from horizontal footage: `fit: "track"` follows the face; `fit: "blur"` keeps the whole frame with a
  blurred fill (better for wide scenes, screenshots, landscape b-roll).
- Every still needs motion: `kenburns-in` (slow push = intimacy, focus), `kenburns-out` (reveal),
  `pan-*` (show a wide scene), `drift` (subtle life).
- `shake` sparingly: impact moments, energy, a handheld feel. motion_amount 0.5-1.
- Punch-ins: 1.15-1.3 for emphasis, 1.4-1.6 for comedic "wait, what?" beats. `ease: 0` snaps (jump cut feel),
  `ease: 0.2-0.4` pushes smoothly (dramatic).

## Retakes and mistakes
Read the transcript (`studio transcribe`). When a sentence is said twice, keep the **last** complete take
(people usually nail it on the final try). Cut stumbles, false starts and "wait let me say that again".

## Before delivering
Render a draft, look at the contact sheet at every cut and at the hook, read the captions, check the ending.
