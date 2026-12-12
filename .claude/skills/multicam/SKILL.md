---
name: multicam
description: Turn one take into a multi-camera edit (wide, medium, close-up, extreme close-up, thirds, dutch, push-in) with hard cuts on phrases or beats, or cut between real or AI-generated angle files of the same moment. Use when the owner says multicam, multiple angles, "more angles", "one shot into eight angles", camera angles, punch-ins, or sends a talking clip filmed on a tripod.
---

# One camera, many angles

Read `docs/craft/glossary.md` (shot sizes, 30-degree rule, cut on phrase) before you start.

## 1. Check the take
- `studio probe` the clip. Best: 4K, tripod (locked-off), the person in the middle with room around them,
  good light. A 1080 selfie works, but close-ups go soft past 2x: tell the owner to film in 4K next time.
- Talking clip: cuts go on phrase ends (default). Music or silent clip: `--cut beats:music.wav` or `every:N`.

## 2. Show the coverage
`studio multicam take.mp4 --sheet angles.jpg --at <a good moment>` makes an **angle sheet**: one frame
through every angle. Look at it. Drop angles that don't work for this take (a mirror with text in shot,
a dutch on a serious line, an extreme close-up that's too soft) with `--angles`.

## 3. Build the cut
```
studio multicam take.mp4 --out projects/<name>/plan.json [--angles medium,close,wide,...] [--cut phrases]
```
- The master's sound runs continuously under every cut (no dips at the cuts). Captions follow the voice.
- Shots are 1.2-3.5 s (`--min-shot/--max-shot`). Hooks want short shots, explanations a little longer.
- Never two near-identical framings back to back (the tool enforces this: the 30-degree rule).
- The order tells a story: open on the medium (hook), go close for the point, go wide to breathe,
  extreme close-up on the line to remember, and end close.

## 4. Real or generated angles
- Second phone, or angles made by a generative video model (Seedance, Veo, Kling, Runway) from a frame of
  the take: `--extra left.mp4,top.mp4 [--offsets 0,0.5]`. Each file is cut at the same timestamps as the
  master, so the moment is continuous ("locked room flow").
- Generative tools are not available inside the studio and cost the owner credits; give them the frame
  and the prompts from `docs/craft/glossary.md` (Generative video). Check every returned clip with
  `studio sheet` for melted hands, face drift and room changes. Keep generated shots short.

## 5. Polish, then review
Add the hook title, SFX on the big cuts (a `whoosh` or `impact` on the first extreme close-up), music
ducked under the voice and a grade, then `studio render` and `studio review` (it must PASS) and look at
a contact sheet before delivering.
