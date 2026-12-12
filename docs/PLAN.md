# Edit plan reference

A plan is a JSON file describing the finished video. Paths are relative to the plan's folder.
Times in `titles`, `sfx`, `overlays`, `voiceover.start` and `music.start` are on the **output timeline**
(seconds from the start of the finished video). Times in `timeline[].in/out` are in the **source clip**.

```jsonc
{
  "format": "reel",              // reel/story 1080x1920 · portrait/feed 1080x1350 · square 1080x1080 · landscape 1920x1080
                                 // or {"width": 1440, "height": 2560}
  "fps": 30,                     // 24 25 30 48 50 60
  "background": "#000000",       // shows behind "contain" fits
  "sources": {"a": "raw/take1.mp4", "logo": "brand/logo.png"},
  "grade": "natural",            // global colour grade (see below), or "lut:path/to/file.cube"

  "timeline": [                  // played in order
    {
      "src": "a",                // a source name (or a path)
      "in": 3.2, "out": 7.8,     // source in/out points (video). Or "dur" from "in".
      "dur": 3,                  // stills: how long to show (default 3)
      "speed": 1.0,              // 0.1 - 8 (audio pitch is preserved)
      "fit": "cover",            // cover: fill & crop · track: fill & follow the face · blur: fit + blurred fill
                                 // (pro look for landscape clips in vertical) · contain: fit with bars
      "focus": [0.5, 0.4],       // point to keep centred when not tracking (0..1)
      "zoom": 1.0,               // static push-in for the whole segment (1.15 = reframe tighter)
      "punch": [{"start": 1.0, "end": 2.5, "scale": 1.25, "ease": 0, "center": "face"}],
                                 // punch-ins, times relative to the segment. ease 0 = hard jump; 0.2-0.4 = smooth push
                                 // center: "face" | "center" | [x, y]
      "motion": "none",          // kenburns-in kenburns-out pan-left pan-right pan-up pan-down drift shake
                                 // (stills default to kenburns-in)
      "motion_amount": 1.0,      // intensity
      "grade": "warm",           // per-segment grade override
      "volume": 1.0, "mute": false,
      "audio_fade_in": 0, "audio_fade_out": 0,
      "flip": false, "reverse": false,
      "frame": [0.36, 0.40],     // where the face / focus sits in the output: rule of thirds, headroom
      "roll": 0,                 // dutch angle in degrees (-20..20), zoomed just enough to hide the corners
      "transition": {"type": "cut", "dur": 0.4}
                                 // transition INTO this segment. Shorthand: "transition": "fade"
    }
  ],

  "titles": [{
    "text": "Line one\nline two",
    "start": 0.2, "end": 2.5,
    "style": "hook",             // hook headline subtitle lower-third label kinetic cta big-number quote chapter
    "anim": "pop",               // none fade pop punch zoom-out slide-up/-down/-left/-right typewriter words
    "pos": "top",                // top upper center lower bottom top-left top-right bottom-left bottom-right left right
                                 // or [x, y]. Named positions automatically move off faces and captions.
    "highlight": ["word"],       // words drawn in the accent colour
    "color": "#FFFFFF", "accent": "#FFD400", "font": "Anton", "size": 0.06, "box": true, "uppercase": true
  }],

  "captions": {                  // or just true
    "source": "dialogue",        // dialogue (transcribe the clips) · voiceover · path to .srt / .words.json
    "style": "bold-pop",         // bold-pop karaoke boxed neon clean minimal
    "y": 0.70, "size": 0.055,    // vertical centre and size (fractions)
    "color": "#FFFFFF", "highlight": "#FFD400",
    "max_words": 3, "uppercase": true, "font": "Montserrat",
    "language": null, "model": "small", "remove_fillers": true
  },

  "voiceover": {"file": "vo", "start": 0.2, "in": 0, "gain_db": 0},   // or a list of these
  "music": {"file": "song", "start": 0, "in": 0, "gain_db": -16, "fade_in": 1, "fade_out": 2,
            "loop": true, "duck": true, "duck_db": 12},
  "sfx": [{"name": "whoosh", "at": 2.4, "gain_db": 0}, {"file": "raw/laugh.wav", "at": 5}],
  "overlays": [{"src": "logo", "start": 0, "end": 99, "pos": "top-right", "width": 0.18, "opacity": 0.9,
                "anim": "fade"}],

  "finish": {"vignette": 0.2, "grain": 0.1, "sharpen": 0.2, "letterbox": 0, "fade_in": 0, "fade_out": 0.5},
  "audio": {"loudness": -14, "true_peak": -1, "enhance_dialogue": true, "denoise": true},
  "brand": {"accent": "#FF3B5C"},  // overrides brand/brand.json for this video
  "output": "out/final.mp4"
}
```

## Transitions
`cut` · `fade` `dissolve` `fadeblack` `fadewhite` `flash` · `wipe-left/right/up/down` ·
`slide-left/right/up/down` · `smooth-left/right/up/down` · `whip-left/right/up/down` · `zoom-in` ·
`circle-open` `circle-close` · `radial` · `pixelize` · `blur` · `squeeze` · `diag` · `distance`

## Grades
`./studio.sh grades` lists them: none natural cinematic warm golden cool moody punchy film vintage bright pastel bw noir.

## Sound effects
`./studio.sh sfx` lists them: whoosh whoosh-long swoosh swipe pop bubble click tap impact hit riser downlifter
ding chime notification shutter glitch typing heartbeat. All are synthesised in code: no licences involved.

## Commands
| Command | What it does |
|---|---|
| `./studio.sh new NAME` | start `projects/NAME/` with raw/, brief.md, plan.json, out/ |
| `./studio.sh probe FILE` | duration, size, fps, audio |
| `./studio.sh transcribe FILE` | word-level transcript (+ .srt), printed with timestamps |
| `./studio.sh autocut FILE --src a` | keep-ranges with pauses and um/uh removed, as timeline entries |
| `./studio.sh scenes FILE` | shot-change times |
| `./studio.sh beats SONG` | BPM, beat and downbeat times for cutting on the beat |
| `./studio.sh tts "text" --out raw/vo.wav --voice en_US-ryan-high` | offline voiceover |
| `./studio.sh validate PLAN` | check a plan |
| `./studio.sh render PLAN [--draft]` | render (draft = half size, fast) |
| `./studio.sh sheet VIDEO --at 1,2.5,4` | contact sheet image for review |
| `./studio.sh qc VIDEO` | delivery check: codec, size, loudness, peaks, black frames |
| `./studio.sh cover VIDEO --at 2 --title "..."` | cover / thumbnail |
| `./studio.sh doctor` | check the install |

## Multicam

`studio multicam take.mp4 --out projects/x/plan.json` writes a plan that cuts one take between camera
angles (`--list` shows them), with the take's sound continuous underneath. Options: `--cut phrases |
every:N | beats:FILE[:N]`, `--angles a,b,c`, `--extra cam2.mp4,cam3.mp4 --offsets 0,0.4` (real or
generated angle files, cut by timestamp), `--sheet angles.jpg --at 2` (angle sheet), `--min-shot`,
`--max-shot`, `--start`, `--end`, `--format`, `--grade`, `--no-captions`.
