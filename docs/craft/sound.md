# Sound

Audio is half the video. Bad sound gets swiped away faster than bad picture.

## Levels (the engine handles mastering)
- Final master: **-14 LUFS integrated, -1 dBTP true peak** (Instagram, Facebook, YouTube, TikTok all normalise
  to around -14). The render measures and corrects this automatically in two passes.
- Dialogue/voiceover is king: everything else sits under it.
- Music under speech: `gain_db` -16 to -22 with `duck: true` (the engine ducks it a further ~12 dB while someone
  speaks and lets it swell in the gaps). Music-only montage: `gain_db` -6 to -10, `duck: false`.
- Sound effects: around 0 dB for accents (pop, click), -4 to -8 dB for whooshes under speech, impacts 0 to +3.

## Dialogue chain (automatic, `audio.enhance_dialogue`)
High-pass at 70 Hz (rumble) -> gentle denoise -> cut mud at 250 Hz -> presence boost at 3.8 kHz -> compressor 3:1.
Turn `denoise` off for music performances; it's tuned for speech.

## Music
- Choose music for the **emotion**, then the tempo: 90-110 BPM chill/explainer, 115-130 upbeat, 140+ hype.
- No track? Write one: `studio music raw/music.wav --dur 10 --mood lofi|dreamy|upbeat --bpm 96 --drop 4.4`.
  It's original (no licence, no copyright claims), prints exact beat/bar times, and `--drop` keeps the
  intro soft and filtered until the reveal, then opens the filter and brings the drums in. Pick a BPM
  that makes the video a whole number of bars (96 BPM: one bar = 2.5 s, so 10 s = 4 bars).
- Cut picture to the music: `studio beats song.mp3`, then put segment boundaries on beats, big moments on downbeats.
- Start music on the first frame or on the first downbeat after the hook. Fade out 1-2 s, or end on a beat hit.
- Only use music you have the right to use: royalty-free libraries with a licence for social media, or tracks
  you add inside the Instagram/Facebook app itself (the safest for personal posts: add the song in-app).

## Sound effects (built in: `studio sfx`)
| Moment | Sound |
|---|---|
| Text/sticker/emoji appears | `pop`, `bubble`, `tap` |
| UI, checkmarks, buttons | `click`, `notification`, `ding` |
| Transition, things flying in | `whoosh`, `swoosh`, `swipe` |
| Reveal, hook statement, before/after | `impact`, `hit` (+ `riser` ending right on the reveal) |
| Release after a drop | `downlifter` |
| Photo / freeze frame | `shutter` |
| Glitch transition | `glitch` |
| Typewriter titles | `typing` |
| Suspense | `heartbeat` |

Rules: place the effect's peak on the visual event (a whoosh's peak is at its middle: start it ~0.3 s early,
`whoosh-long` ~0.6 s early, `riser` ends at its last sample: start it 2 s before the reveal). Don't stack more than
one effect per second in talking videos. Silence before an impact makes it hit twice as hard.

## Voiceover
- Script for the ear: short sentences, one idea each, ~150-170 words per minute (about 2.6 words/second).
- Generated voices: `studio tts` (offline Piper) or the ElevenLabs connector when available (most natural).
- Leave 0.15-0.3 s before the first word. Let picture breathe for a beat after big lines.
