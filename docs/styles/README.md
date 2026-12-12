# Style library: what pro editors do, written down so we can do it on purpose

Each card below comes from reference reels the owner sent. Instagram pages can't be played from here (login
wall), so a card is **verified** only once the owner has sent the video file and it was broken down with
`studio ref` (numbers + a frame every 0.5 s). Until then it is built from the page's caption and comments.

| Style | Seen in | Status | How to make it |
|---|---|---|---|
| Studio cut-out | aslaniedits (3 reels) | from page text | `style: "studio"` in a promo brief, or a scene with `bg: studio` + `video` with `matte: true` and a giant `text` layer **before** it (so it sits behind the person) |
| Dense sound design | aslaniedits ("the power of SFX") | from page text | a sound on every move, word and tap; layer a whoosh + a hit on big moves; riser into every drop |
| Clean motion, tight pacing | aslaniedits ("the pacing is what keeps me watching") | from page text | big move every beat or two, expo-out arrivals, ease-in exits, no shot over ~2 s |
| Same take, two versions | viashaan | from page text | `templates/scene.before-after.json`: raw left, edit right, labelled, a headline on top |
| Delegation / leadership talking piece | vanshh_co | **video needed** | owner asked to change the chair/seating: needs the reel file to see what changes |

## Studio cut-out (aslaniedits)
- Person cut out (MediaPipe selfie segmenter) onto a seamless white cyclorama with a soft contact shadow.
- Medium shot: head top around 18% of the frame, body running off the bottom; edges feathered.
- One giant word in the brand colour behind or just above the head; short dark kinetic lines in front.
- White flash on the cut out of the shot; works best when filmed against a plain wall at chest height.

## Same take, two versions (viashaan)
- Black frame, two 9:16 boxes with rounded corners, muted grey label left ("What I filmed"), white label with
  an accent word right ("What Claude made"), a two-line headline on top. Hold 5-8 s, music under.
- Caption/CTA pattern on the post: "Comment X and I'll send the breakdown" drives comments (1.6K on 1.7K likes).
