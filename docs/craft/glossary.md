# Editor's glossary: the words pros use, and how to do each one here

The vocabulary of cutting, camera, motion, sound and colour, each with what it is, when to reach for it,
and the studio feature that does it. When the owner (or a reference reel) names a technique, look it up
here first.

## Shot sizes (how much of the person fills the frame)

| Term | What it is | Use it for | In the studio |
|---|---|---|---|
| EWS / extreme wide | Person is small in a big space | Place, scale, opening | `multicam` `wide` from a wide take |
| WS / wide, full shot | Head to toe | Context, body language | `multicam` angle `wide` |
| MS / medium | Waist up | The default talking shot | angle `medium` |
| MCU / medium close-up | Chest up | Talking heads that feel personal | `medium` on a selfie take |
| CU / close-up | Head and shoulders | Emotion, emphasis | angle `close`, or `punch` |
| ECU / extreme close-up | Eyes, mouth, a detail | The one line to remember, product details | angle `extreme-close` |
| Insert | A tight shot of an object or screen | Showing the thing being talked about | B-roll segment, 3D phone scene |

## Angles and framing

| Term | What it is | In the studio |
|---|---|---|
| Eye level | Camera at the eyes: neutral, honest | default |
| High / low angle | Looking down (smaller, softer) / looking up (powerful) | needs a real camera move; `extra` angle files |
| Dutch angle / dutch tilt | Horizon tilted 5-15 degrees: tension, energy, a punchline | angle `dutch`, segment `"roll": 9` |
| OTS / over the shoulder | Framed past someone's shoulder | a second camera, or a generated angle file |
| POV | What the person sees | a real POV clip as B-roll |
| Reverse angle / reverse shot | The other side of the action | angle `mirror` (flipped: avoid with text in shot) |
| Rule of thirds | The subject on a third line, not dead centre | segment `"frame": [0.36, 0.4]`, angles `medium-left/right` |
| Looking room / lead room | Space in front of where the person looks | put them on the opposite third |
| Headroom | Space above the head; small in vertical video | `"frame": [x, 0.40]` puts the eyes about 40% down |
| Safe zones | Areas Instagram covers with buttons and captions | `docs/craft/look.md`; the review checks text placement |
| Reframe / punch-in / digital zoom | Cropping into a high-res shot to make a tighter shot | `zoom`, `punch`, `fit: track` |

## Camera moves

| Term | What it is | In the studio |
|---|---|---|
| Pan / tilt | Camera turns left-right / up-down | `motion: pan-left/right/up/down` |
| Dolly in / push-in | Camera travels towards the subject: builds weight | angle `push`, `motion: kenburns-in` |
| Pull-out | Travels away: reveal, ending | `motion: kenburns-out` |
| Truck / track | Camera slides sideways | `pan-*` on a wide shot |
| Zoom / crash zoom / snap zoom | Lens zoom; a crash zoom is fast and violent | `punch` with `ease: 0` (snap) or `ease: 0.2`; motion scene `zoomblur` |
| Whip pan | A very fast pan that blurs into the next shot | transition `whip-left/right` (or a motion-scene `zoomblur`) |
| Handheld / camera shake | Natural wobble: energy, realism | `motion: shake`; motion scene `shake` hits on impacts |
| Orbit / arc | Camera circles the subject | needs real or generated angles; the effects add-on `orbit` for text |
| Locked-off | Tripod, no movement at all | what you film for multicam; the edit adds the movement |
| Gimbal | Stabilised, floating moves | film it; `motion: drift` imitates a slow float |

## Cuts and edits

| Term | What it is | In the studio |
|---|---|---|
| Hard cut / straight cut | Instant change of shot, no transition | `transition: cut` (default) |
| Jump cut | A cut within the same shot that removes a pause | `autocut` |
| Multicam | Cutting between several cameras that filmed the same moment | `studio multicam` |
| Angle | One camera's view in a multicam | `multicam --list` |
| Coverage | All the angles you have of a moment | the angle sheet |
| Master shot | The wide angle that covers the whole scene | angle `wide` |
| 30-degree rule | Consecutive shots of the same subject must differ by at least 30 degrees or a clear size change, or the cut looks like a mistake | `multicam` never cuts between two near-identical framings |
| 180-degree rule | Keep the camera on one side of the action so left and right stay consistent | don't put `mirror` next to real side angles |
| Cut on action | Cut in the middle of a movement: the motion hides the cut | place cuts at gestures (`studio sheet` to find them) |
| Cut on the beat | Cuts land on the music's beats | `multicam --cut beats:music.wav`, `beats`, the review's rhythm check |
| Cut on phrase / breath | Cut where the speaker pauses or ends a sentence | `multicam --cut phrases` (default) |
| J-cut | The next shot's sound starts before its picture | offset the `voiceover` / sound under the cut |
| L-cut | The previous shot's sound carries on over the next picture | same; multicam keeps the voice continuous under every cut |
| Match cut | Two shots joined by matching shape, motion or position | the effects add-on `match-cut`; plan the frames with `sheet` |
| Smash cut | A sudden cut from quiet to loud, or calm to chaos | hard cut plus an `impact` SFX and a flash |
| Cutaway / B-roll | Other footage over the voice: screens, product, places | extra timeline segments with the talking audio as `voiceover` |
| Montage | A quick series of shots that compress time | `plan.reel.json`, `every:0.6` cuts |
| Pacing / rhythm | How long shots last; 1-3 s on reels | the review's pacing check; `--min-shot / --max-shot` |
| Room flow / locked room / continuity | The room, light and action stay consistent across cuts, so it feels like one moment | multicam from one take; generated angles must come from the same frame |
| Timestamps / timecode / sync | Matching angles by time so speech lines up | multicam cuts every angle at the same source time; `--offsets` to sync |

## Transitions

Cut (default and most used), crossfade/dissolve (time passing), dip to black/white, flash, light leak,
whip, zoom, slide, wipe, pixelize. The engine has 30 (`docs/PLAN.md`). Pros use a hard cut 90% of the time. A
transition has to earn its place on a beat or a scene change.

## Motion graphics

| Term | What it is | In the studio |
|---|---|---|
| Keyframe | A value at a moment; the engine animates between keyframes | `keys` in motion scenes |
| Easing | The curve of an animation: linear, ease-in/out, expo, back (overshoot) | `ease` |
| Motion blur | Blur along fast motion; makes animation look filmed, not computed | automatic in the 3D phone; `zoomblur` |
| Kinetic typography | Text that moves with the words | motion `text` layers; captions `bold-pop` |
| Mask reveal | Text or picture revealed by a moving edge | text anim `rise` |
| Speed ramp | Speed changes smoothly within a clip (slow-mo into normal) | segment `speed` per shot; effects add-on `speed ramp` |
| Parallax | Layers moving at different speeds for depth | text behind the person (studio style) |
| Rotoscope / matte / cut-out | Separating the person from the background | `matte: true` (person cut-out, sharp edges) |
| Chroma key / green screen | Removing a green backdrop | use the cut-out; film against a plain wall |
| Tracking | Something follows a moving point (face, phone) | `fit: track`, tap ripples follow the phone |
| 3D mockup | Screens inside a rotating device | motion `phone` layer |
| End card | The final logo and call-to-action frame | `templates/scene.endcard.json` |

## Sound

| Term | What it is | In the studio |
|---|---|---|
| SFX | Sound effects: whoosh, pop, click, riser, impact, hit | `sfx` (19 built in) |
| Sound design | A sound on every move, word and tap | promo builds it; see `docs/styles` "Dense SFX" |
| Riser / drop | A building sound, then the beat lands | `music --drop`, `riser` + `impact` SFX |
| Ducking | Music dips under the voice | `music.duck_db` |
| Room tone | The quiet sound of the room, used to fill gaps | keep a second of it; never total silence under speech |
| LUFS | Loudness; reels are mastered to -14 LUFS | automatic; `qc` checks it |
| VO / voiceover | Narration recorded or generated separately | `tts`, `voiceover` |

## Colour

| Term | What it is | In the studio |
|---|---|---|
| Colour correction | Fixing exposure and white balance so shots match | `grade: natural` |
| Colour grade | The creative look (warm, cinematic, moody) | `studio grades` lists them all |
| LUT | A saved colour transform file | `grade: "lut:path/to/look.cube"` |
| HDR / SDR, tone-mapping | iPhone HDR must be converted for normal screens | automatic |
| Skin tones | Faces must stay natural under any grade | every grade protects skin |

## Generative video (AI-made shots)

Tools like **Seedance** (ByteDance), Veo, Kling and Runway make new video from a frame and a prompt. That
includes new camera angles of a scene that was filmed with one camera. They are not available inside this
studio, and they cost credits on their own sites. The workflow that works with this studio:

1. Film one locked-off take. Run `studio multicam take.mp4 --sheet angles.jpg --at <s>` for the frame.
2. In the generative tool, give it that frame and ask for each angle ("same room, same lighting, camera
   45 degrees to the left at chest height, the person keeps talking"), at the same length as the take.
3. Bring the clips back and cut them by timestamp:
   `studio multicam take.mp4 --extra left.mp4,top.mp4,ots.mp4 --out plan.json`. The voice stays on the
   real take, so lip sync only has to hold on the generated shots: keep those short (1-2 s) or use them
   while the person isn't talking.
4. Check every generated shot with `sheet` for melted hands, changing faces and room changes before it
   goes in. Generated people must be the owner themselves, never someone else's likeness.
