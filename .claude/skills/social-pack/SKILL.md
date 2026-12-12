---
name: social-pack
description: Prepare everything needed to post a finished video on Instagram or Facebook - cover image, post caption, hashtags, alt text, posting tips. Use after a render, or when the owner asks for a caption, thumbnail, cover or hashtags.
---

# Post-ready package

1. **Cover**: find the strongest frame (eye contact, the result, peak emotion) with `./studio.sh sheet`.
   Take it from the **source clip** (no burned-in captions), at the source time:
   ```bash
   ./studio.sh cover raw/clip.mp4 --at 12.4 --title "3 editing secrets" --accent secrets --out out/cover.jpg
   ```
   It crops around the face and keeps the title off it automatically.
   4-6 words max. Check the image: title inside the centre 3:4 area, face not covered. Also make
   `--format portrait` if posting to the feed.
2. **Post copy** in `projects/NAME/post.md` (rules in docs/craft/social.md):
   - Hook line under 125 characters (different wording from the on-screen hook).
   - 2-4 short lines of value or story, in the owner's voice (brand/brand.json `tone`).
   - A question or CTA. 3-8 specific hashtags. Location / tags if relevant.
   - Alt text: one plain sentence.
   - Give 2 alternative hook lines so the owner can choose.
3. **Music note**: if the video has no music or only royalty-free music, suggest a trending sound to add
   in-app (Instagram/Facebook licence it for personal posts).
4. Deliver: video, cover, post copy (paste the copy in the chat too so it's easy to copy on a phone).
