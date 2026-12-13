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

## Web apps and SaaS (desktop UI in a vertical reel)

Phones suit mobile apps. A web product is shown as **browser windows in 3D** with **UI callouts**:

1. **Capture real screens from the live site** with Playwright (`deviceScaleFactor` 2.5-3 so text stays
   sharp when the window is enlarged). Many landing pages carry polished sample-data previews of the app;
   capture those windows by position rather than old dashboard screenshots, which can show real customer
   data or personal emails. Never use a screen with someone's personal data.
2. **Windows:** round the corners (alpha), use them as `image` layers with `yaw`/`pitch` and
   `"device": "window"`, about 0.86 of the frame width, and keep them **fully inside the frame** once they
   settle. Windows and cards resting cut off by the edge look broken on a phone (the owner's verdict on
   the first RunMyPharmacy cut); the renderer warns and the review blocks it. Readability comes from the
   callouts, not from oversizing the window. Only wipes and deliberate peeks bleed (`"bleed": true`).
3. **Callouts:** capture single UI elements (a revenue card, the "complete sale" button, an expiry badge)
   and pop them out of the window towards the camera (`z` -0.1 to -0.2, `back` ease, shadow). This is what
   makes a dense UI readable and is the core move of SaaS promos.
4. **One feature per bar** (2 s at 120 BPM): headline at the top (0.075-0.09), window entering on a
   different axis each time, one or two callouts, a sound on every pop.
5. **Brand-colour wipes on the cuts:** a full-frame brand-colour panel slides in over the last 0.22 s of a
   scene and out of the first 0.26 s of the next, alternating colour and direction. Light UI on a light
   background otherwise cuts softly; the wipe gives every bar a hit.
6. **Fast moves need `"motion_blur": 64`** in the scene: with the default cap, a large window moving fast
   strobes into stripes instead of blurring.
7. **Structure:** problem hook -> logo reveal with the dashboard rising -> 3-4 features -> "everything
   included" cascade -> offer (only claims the site itself makes) -> end card with the URL.
8. **Voiceover versions (any language):** write one short line per scene from claims the site makes, and
   generate one take of the whole script so the read flows (ElevenLabs `eleven_v4` with `[excited]`/`[warmly]`
   and `[pause]` between lines; check the take by transcribing it back with `studio transcribe`). Then
   fit the picture to the voice, not the voice to the picture:
   - Prefer one continuous take with full sentences (no `[pause]` tags): it sounds like a real voiceover,
     where a take chopped into lines with gaps sounds like a list. Cut the picture on the beat nearest
     to just before each sentence starts (word timings come with the take); the end card takes what is
     left. Only split the take into lines when there is spare time and the read needs air.
   - Lengthen each scene to hold its sentence. Move the settle keys and the outgoing wipe to the new end.
   - For 25-30 s cuts, play entrances about 1.5x slower (pops ~0.5 s, text reveals ~0.75 s, wipes ~0.35 s):
     at 16 s pace the same moves read as rushed under a voice (the owner's note: "too fast").
   - Land key on-screen words on the spoken word ("on paper?" on "کاغذ", "All included." on "سب کچھ شامل").
   - Scenes now run 3-4.5 s, so add a hard punch-in on the beat (1.05-1.08, `"ease": 0`, centred) once
     the entrances settle, and a second one a little tighter (+0.03) in scenes of 4 s or more. Check the
     tightest punch on a contact sheet: headlines and edge cards must keep a margin. The review counts
     planned punches as cuts. Slower pops linger at their overshoot, so keep wide cards at 0.8 of the frame.
   - Music ducks under the voice (`"duck": true, "duck_db": 9`) and sound effects drop 3 dB.
   The project build scripts stay local (git-ignored) with the footage.
9. **Before using a site's own screens:** look at every one at full size. Crop off anything personal (a
   phone number in a store header, a real email) and anything that looks broken on camera (an order
   "waiting 2002m"). Compare the claims across pages: when the home page and the pricing page disagree on
   price, leave prices out and use the claims they agree on. Capture the nav logo as an element screenshot
   at 8x scale rather than a favicon or og image.
