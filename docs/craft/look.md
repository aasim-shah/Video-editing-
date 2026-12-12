# Look: colour, type, motion graphics

## Colour grading
Grade for mood, but keep skin tones natural: viewers forgive anything except grey or orange faces.

| Grade | Use it for |
|---|---|
| `natural` | default polish for any footage |
| `warm`, `golden` | people, lifestyle, food, sunsets, cosy |
| `cinematic` | storytelling, travel, anything "filmic" (teal shadows, warm skin) |
| `moody` | drama, night, serious topics |
| `punchy` | products, sports, high-energy: bold contrast and colour for small screens |
| `film`, `vintage` | nostalgia, memories, analogue feel (pair with `finish.grain`) |
| `bright`, `pastel` | beauty, fashion, clean "aesthetic" content |
| `cool` | tech, cities, winter |
| `bw`, `noir` | timeless, emotional, or to separate a flashback |

- One grade per video (per-segment `grade` only to match mismatched cameras or mark a flashback).
- Finishing: `vignette` 0.15-0.3 draws the eye to the centre; `grain` 0.1-0.3 makes digital footage feel filmic
  and hides compression; `sharpen` 0.2 for soft phone footage. `letterbox` 0.1 for a cinematic widescreen feel in
  landscape.
- Any .cube LUT works: `"grade": "lut:luts/my.cube"`.

## Typography
- Bundled fonts (open licence): **Montserrat** (Regular to Black), **Anton**, **Bebas Neue**, **Archivo Black**,
  **Playfair Display**, **Permanent Marker**, **Space Mono**.
- Max 2 typefaces per video. Default pairing: Montserrat Black (titles) + Montserrat (captions).
- Hook titles: 3-7 words, highlight the 1-2 words that matter (`highlight`).
- Big numbers/stats: `big-number` style (Anton, accent colour) with `punch`.
- Elegant/emotional: `quote` (Playfair) with `fade`. Chapters: `chapter` (Bebas Neue).

## Captions (most people watch muted)
- `bold-pop`: uppercase, heavy outline, active word in the accent colour. The default for Reels.
- `boxed`: text on black boxes, very legible on busy footage.
- `karaoke`: words fill with colour as they're spoken.
- `clean` / `minimal`: sentence case, calmer: interviews, aesthetic content.
- `neon`: glow outline in the accent colour, night/party vibes.
- 2-4 words per caption for Reels. Keep them in the centre band (y 0.62-0.72), never in the bottom 20 %.

## Safe zones (Instagram/Facebook Reels, 1080x1920)
- Top ~220 px: account name / "Reels" header. Bottom ~380 px: caption text, audio name, buttons.
  Right ~140 px: like/comment/share buttons.
- Keep all text between y = 0.12 and 0.80, and away from the right edge.
- The profile grid shows a **3:4 crop of the centre** (1080x1440): the cover title must sit inside it.
- Named title positions automatically avoid faces and captions; explicit `[x, y]` positions don't.

## Title animation
- `pop`: friendly default. `punch`: impact (scale-down + blur). `words`: kinetic word-by-word build, great for
  hooks. `typewriter`: with the `typing` sound. `slide-*`: lower thirds, labels. `fade`: calm. `zoom-out`: slow
  cinematic settle.
- Titles should appear *with* the line that says them, and leave before the next idea.

## Motion
- Stills always move (Ken Burns). Slow pushes for emotion, faster pans for energy.
- Keep motion consistent within a sequence (all pushes in, or alternate in/out with purpose).

## iPhone HDR footage
iPhones record HDR (10-bit HLG / Dolby Vision) by default. The engine detects it and tone-maps to standard
Rec.709 automatically, everywhere footage is read (render, face tracking, contact sheets, covers), so colours and
brightness look right on every phone. 60 fps clips make smooth 0.5x slow motion (`"speed": 0.5`).
Grade real skin gently: check faces on a contact sheet with 2-3 grades side by side before committing.
