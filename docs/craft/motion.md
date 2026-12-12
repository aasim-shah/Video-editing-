# Motion design: how pro app and product reels are built

What separates an agency-grade reel from a slideshow (researched from app-promo templates, reel editing
guides and build-in-public founders; applied and checked on a real CloudWink reel):

1. **Hook on frame 0.** Text is already on screen in the first frame and makes sense with the sound off.
   Lead with the problem ("Where do all my photos actually live?"), not the product.
2. **Nothing static for more than ~1.5 s.** Every shot moves: a push, a drift, a 3D turn, a screen change.
3. **The product is the hero, in a device.** Never a flat screenshot: a 3D phone that flies in, settles with a
   long ease, then drifts. Swap the screen on a beat. Show 2-3 features max, one line each.
4. **Kinetic type.** Big, bold, two short lines, one accent word in the brand colour. Words rise from behind a
   mask, staggered, and leave the same way. Over busy footage, put lines on solid pills.
5. **Brand system.** The brand's own colours, font and background glow in every motion shot; the logo end
   card holds for ~1 s.
6. **Cut on the music.** Bars and beats from `studio music` (or `studio beats`). Big changes on bars.
7. **Every visual change has a sound.** Whoosh for flights, swipe for screen swaps, impact on the drop, pop
   or bubble for the logo, ding on the end card. Riser into the drop.
8. **Real motion blur and easing.** Expo-out for arrivals, ease-in for exits, back-out for logo pops.

## Structure for a 10 s app reel (96 BPM, 1 bar = 2.5 s)
| Bar | Shot | Type |
|---|---|---|
| 1 | Face, spotlight / push, the problem as a question | pills over the chest |
| 2 | Drop: 3D phone flies in, screen swaps on beat 3 | feature line 1, then 2 |
| 3 | Three phones fan in, then fly out (ease-in) | feature line 3 |
| 4a | Face again, zoom-blur landing | "so I'm building it." |
| 4b | Logo end card: icon pops, wordmark rises, tagline | name + promise |

## Tools
- `studio promo brief.promo.json` builds this whole structure from a brief (template:
  `templates/promo.brief.json`) and runs the director's review. Fine-tune `scenes/*.json`, then `--skip-build`.
- `studio review out/final.mp4 --plan plan.json`: the pro rubric. 85+ and no blockers, or it isn't finished.
- `studio motion scene.json out.mp4` renders a scene: `video` (with zoom/zoom-blur keys), `phone`
  (3D device, screen swaps, adaptive motion blur, shadow), `text` (rise / pop / fade, accent words, pills),
  `image` (logos, stickers), `flash` (white flash or warm light leak), `bg` glow in brand colours.
  Phones: screens can be stills, long captures that scroll (`"scroll": [[t, 0], [t2, 1]]`) or screen recordings;
  `taps` draw finger-tap ripples in screen coordinates (they follow the phone in 3D); `shake` adds a decaying
  camera shake on impacts (`[[t, amount]]`, also on `video`); `video` layers take `vignette` (0-1).
  Keyframes carry values forward like After Effects. Templates: `templates/scene.*.json`.
- Crop phone screens out of App Store screenshots (no frame, rounded corners) before using them.
- Assemble the scenes with a normal plan (hard cuts: the motion is inside the scenes), add music and SFX.
