# Social posting: Instagram & Facebook

## Formats (render with the matching `format`)
| Placement | Format | Size | Notes |
|---|---|---|---|
| Reels (IG + FB) | `reel` | 1080x1920 (9:16) | 15-60 s sweet spot, up to 90 s for reach; 30 fps |
| Stories | `story` | 1080x1920 | 15 s per story card |
| Feed post (IG + FB) | `portrait` | 1080x1350 (4:5) | takes the most feed space |
| Square | `square` | 1080x1080 | carousels, older layouts |
| Facebook / YouTube landscape | `landscape` | 1920x1080 | |

Delivery spec (the renderer does this): H.264 High, yuv420p, 30 fps, AAC 48 kHz 256 kbps, -14 LUFS, +faststart.

## What to deliver for every post
1. `out/final.mp4` (and `final.srt` captions file when there's speech)
2. A cover image: `studio cover out/final.mp4 --at <best frame> --title "..."`. Pick a frame with eye contact
   or the clearest result. Keep the title inside the centre 3:4 area (profile grid crop).
3. Post copy (write it in `projects/NAME/post.md`):
   - **First line = hook** (it's all people see before "more"). Under 125 characters.
   - 2-4 short lines of value or story. One emoji max per line, if any.
   - A question or clear CTA ("Which one would you try?" / "Save this for later").
   - 3-8 relevant hashtags: a mix of broad (#reels) and specific (#barberlife). Not 30.
   - Tag places/people/brands that are actually in the video.
4. Alt text: one sentence describing the video (accessibility).
5. Best time to post: when the audience is awake and scrolling (lunch, 7-10 pm local); consistency beats timing.

## Music on Instagram / Facebook
For personal posts, the safest way to use popular songs is to add them **inside the app** when posting
(their licence covers it). Export the video with no music, or with original/royalty-free music only. If a video
has copyrighted music baked in, it can be muted or blocked.

## Hooks that work (adapt, don't copy)
- "Stop doing X if you want Y."
- "I tried X for 30 days. Here's what happened."
- "3 things nobody tells you about X."
- "This is how I X in under Y minutes."
- Start with the result ("before/after"), then show how.
- A bold, specific claim or a number.
- Visual hook: motion, a surprising image, a close-up, a punch-in on the first word.

## Accessibility
Always caption speech. Keep contrast high (outlined or boxed text). Don't rely on colour alone.
