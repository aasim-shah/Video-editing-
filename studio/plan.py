"""The edit plan: a JSON document describing a finished video.

Claude (or a person) writes the plan; `studio render` turns it into a video. Every field has a
sensible default, so a minimal plan is just sources plus a timeline. See docs/PLAN.md.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .media import AUDIO_EXT, StudioError, probe

FORMATS: dict[str, tuple[int, int]] = {
    "reel": (1080, 1920),       # Instagram / Facebook Reels, Stories, TikTok, Shorts (9:16)
    "story": (1080, 1920),
    "portrait": (1080, 1350),   # Instagram / Facebook feed post (4:5)
    "feed": (1080, 1350),
    "square": (1080, 1080),     # 1:1
    "landscape": (1920, 1080),  # YouTube / Facebook landscape (16:9)
}

FITS = {"cover", "contain", "blur", "track"}
MOTIONS = {"none", "kenburns-in", "kenburns-out", "pan-left", "pan-right", "pan-up", "pan-down", "drift", "shake"}
TRANSITIONS = {
    # friendly name -> ffmpeg xfade transition
    "cut": None,
    "fade": "fade", "dissolve": "dissolve", "fadeblack": "fadeblack", "fadewhite": "fadewhite",
    "flash": "fadewhite",
    "wipe-left": "wipeleft", "wipe-right": "wiperight", "wipe-up": "wipeup", "wipe-down": "wipedown",
    "slide-left": "slideleft", "slide-right": "slideright", "slide-up": "slideup", "slide-down": "slidedown",
    "smooth-left": "smoothleft", "smooth-right": "smoothright", "smooth-up": "smoothup", "smooth-down": "smoothdown",
    "whip-left": "hlwind", "whip-right": "hrwind", "whip-up": "vuwind", "whip-down": "vdwind",
    "zoom-in": "zoomin", "circle-open": "circleopen", "circle-close": "circleclose",
    "radial": "radial", "pixelize": "pixelize", "blur": "hblur", "squeeze": "squeezeh",
    "diag": "diagtl", "distance": "distance",
}
TITLE_STYLES = {"hook", "headline", "subtitle", "lower-third", "label", "kinetic", "cta", "big-number", "quote", "chapter"}
TITLE_ANIMS = {"none", "fade", "pop", "punch", "slide-up", "slide-down", "slide-left", "slide-right", "typewriter",
               "words", "zoom-out"}
CAPTION_STYLES = {"bold-pop", "clean", "boxed", "karaoke", "minimal", "neon"}


def _num(d: dict, key: str, default: float, lo: float | None = None, hi: float | None = None, where: str = "") -> float:
    v = d.get(key, default)
    if v is None:
        return default
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise StudioError(f"{where}{key} must be a number, got {v!r}")
    if lo is not None and v < lo:
        raise StudioError(f"{where}{key} must be >= {lo}, got {v}")
    if hi is not None and v > hi:
        raise StudioError(f"{where}{key} must be <= {hi}, got {v}")
    return v


def _pick(d: dict, key: str, default: str, allowed: set[str], where: str = "") -> str:
    v = d.get(key, default)
    if v not in allowed:
        raise StudioError(f"{where}{key} must be one of {sorted(allowed)}, got {v!r}")
    return v


def parse_color(value: str | None, default: str = "#FFFFFF") -> str:
    v = (value or default).strip()
    if not v.startswith("#"):
        v = "#" + v
    if len(v) == 4:
        v = "#" + "".join(c * 2 for c in v[1:])
    if len(v) != 7:
        raise StudioError(f"Colours are hex like #FFD400, got {value!r}")
    int(v[1:], 16)
    return v.upper()


@dataclass
class Punch:
    start: float
    end: float
    scale: float = 1.25
    ease: float = 0.0           # seconds of zoom ramp; 0 = hard jump-cut punch
    center: str | list = "face"  # "face" | "center" | [x, y] (0..1 of the frame)


@dataclass
class Transition:
    type: str = "cut"
    dur: float = 0.0

    @property
    def xfade(self) -> str | None:
        return TRANSITIONS[self.type]


@dataclass
class Segment:
    src: str
    path: Path
    kind: str
    src_in: float
    src_out: float
    speed: float = 1.0
    fit: str = "cover"
    zoom: float = 1.0
    focus: list | None = None   # [x, y] 0..1 point to keep centred (when not tracking faces)
    punches: list[Punch] = field(default_factory=list)
    motion: str = "none"
    motion_amount: float = 1.0
    grade: str | None = None
    volume: float = 1.0
    mute: bool = False
    audio_fade_in: float = 0.0
    audio_fade_out: float = 0.0
    transition: Transition = field(default_factory=Transition)
    flip: bool = False
    reverse: bool = False
    frame: list | None = None   # [x, y] where the face/focus sits in the output (0.5, 0.5 = centre; 0.33 = third)
    roll: float = 0.0           # dutch angle in degrees (the frame is zoomed just enough to hide the corners)
    index: int = 0

    @property
    def duration(self) -> float:
        """Length on the output timeline (seconds)."""
        return (self.src_out - self.src_in) / self.speed


@dataclass
class Title:
    text: str
    start: float
    end: float
    style: str = "headline"
    anim: str = "pop"
    pos: str | list = "center"
    color: str | None = None
    accent: str | None = None
    font: str | None = None
    size: float | None = None   # fraction of frame height
    box: bool | None = None
    uppercase: bool | None = None
    highlight: list[str] = field(default_factory=list)  # words drawn in the accent colour


@dataclass
class Overlay:
    path: Path
    start: float
    end: float
    pos: str | list = "top-right"
    width: float = 0.22       # fraction of frame width
    opacity: float = 1.0
    anim: str = "fade"
    margin: float = 0.05


@dataclass
class Captions:
    source: str = "dialogue"     # dialogue | voiceover | path to .srt / .words.json (output time)
    style: str = "bold-pop"
    y: float = 0.70              # vertical centre, fraction of frame height
    size: float = 0.055          # fraction of frame height
    color: str = "#FFFFFF"
    highlight: str = "#FFD400"
    max_words: int = 3
    uppercase: bool = True
    font: str = "Montserrat"
    language: str | None = None
    model: str = "small"
    remove_fillers: bool = True


@dataclass
class AudioTrack:
    path: Path
    start: float = 0.0          # where it begins on the output timeline
    src_in: float = 0.0
    gain_db: float = 0.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    loop: bool = False
    duck: bool = True           # music only: dip under speech
    duck_db: float = 12.0


@dataclass
class Sfx:
    name: str
    at: float
    gain_db: float = 0.0
    path: Path | None = None


@dataclass
class Finish:
    vignette: float = 0.0       # 0..1
    grain: float = 0.0          # 0..1
    sharpen: float = 0.0        # 0..1
    letterbox: float = 0.0      # 0..0.2 bar height as fraction of frame height
    fade_in: float = 0.0        # fade from black at the start (s)
    fade_out: float = 0.0       # fade to black at the end (s)


@dataclass
class AudioSettings:
    loudness: float = -14.0     # integrated LUFS target (Instagram/Facebook/YouTube ~ -14)
    true_peak: float = -1.0
    enhance_dialogue: bool = True
    denoise: bool = True


@dataclass
class Plan:
    base_dir: Path
    width: int
    height: int
    fps: int
    background: str
    segments: list[Segment]
    titles: list[Title]
    overlays: list[Overlay]
    captions: Captions | None
    voiceover: list[AudioTrack]
    music: AudioTrack | None
    sfx: list[Sfx]
    grade: str
    finish: Finish
    audio: AudioSettings
    output: Path
    brand: dict[str, Any]

    @property
    def duration(self) -> float:
        total = sum(s.duration for s in self.segments)
        total -= sum(s.transition.dur for s in self.segments[1:])
        return max(total, 0.0)

    def segment_starts(self) -> list[float]:
        """Output-timeline start time of each segment (transitions overlap the previous one)."""
        starts, t = [], 0.0
        for i, s in enumerate(self.segments):
            if i > 0:
                t -= s.transition.dur
            starts.append(t)
            t += s.duration
        return starts


def load_brand(base_dir: Path, raw: dict) -> dict:
    """Brand kit: colours, fonts, handle. Looks for plan["brand"], then brand/brand.json up the tree."""
    brand: dict = {}
    for parent in [base_dir, *base_dir.parents]:
        f = parent / "brand" / "brand.json"
        if f.exists():
            brand = json.loads(f.read_text())
            break
    if isinstance(raw.get("brand"), dict):
        brand.update(raw["brand"])
    return brand


def load_plan(path: str | Path, overrides: dict | None = None) -> Plan:
    path = Path(path).resolve()
    if not path.exists():
        raise StudioError(f"Plan not found: {path}")
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise StudioError(f"{path.name} is not valid JSON: {e}")
    if overrides:
        raw.update(overrides)
    return parse_plan(raw, path.parent)


def parse_plan(raw: dict, base_dir: Path) -> Plan:
    base_dir = Path(base_dir).resolve()

    fmt = raw.get("format", "reel")
    if isinstance(fmt, dict):
        width, height = int(fmt["width"]), int(fmt["height"])
    elif fmt in FORMATS:
        width, height = FORMATS[fmt]
    else:
        raise StudioError(f"format must be one of {sorted(FORMATS)} or {{\"width\":..,\"height\":..}}, got {fmt!r}")
    if width % 2 or height % 2:
        raise StudioError("width and height must be even numbers")
    fps = int(raw.get("fps", 30))
    if fps not in (24, 25, 30, 48, 50, 60):
        raise StudioError(f"fps must be 24, 25, 30, 48, 50 or 60, got {fps}")

    sources_raw = raw.get("sources", {})
    if not isinstance(sources_raw, dict) or not sources_raw:
        raise StudioError('sources must map short names to files, e.g. {"a": "raw/take1.mp4"}')

    def resolve(p: str) -> Path:
        q = Path(p).expanduser()
        return q if q.is_absolute() else (base_dir / q)

    sources = {name: resolve(p) for name, p in sources_raw.items()}

    def source_path(name_or_path: str, where: str) -> Path:
        if name_or_path in sources:
            return sources[name_or_path]
        p = resolve(name_or_path)
        if p.exists():
            return p
        raise StudioError(f"{where}: unknown source {name_or_path!r} (add it to \"sources\")")

    brand = load_brand(base_dir, raw)

    # ---- timeline -------------------------------------------------------------------------
    timeline = raw.get("timeline")
    if not timeline:
        raise StudioError("timeline is empty: add at least one segment")
    segments: list[Segment] = []
    for i, s in enumerate(timeline):
        where = f"timeline[{i}]."
        if "src" not in s:
            raise StudioError(f"{where}src is required")
        p = source_path(s["src"], f"timeline[{i}]")
        info = probe(p)
        if info.kind == "audio":
            raise StudioError(f"timeline[{i}]: {p.name} has no picture; use it as voiceover, music or sfx")
        speed = _num(s, "speed", 1.0, 0.1, 8.0, where)
        if info.kind == "image":
            src_in = 0.0
            dur = _num(s, "dur", 3.0, 0.1, None, where)
            src_out = dur * speed
        else:
            src_in = _num(s, "in", 0.0, 0.0, None, where)
            if "dur" in s and "out" not in s:
                src_out = src_in + _num(s, "dur", 0, 0.05, None, where) * speed
            else:
                src_out = _num(s, "out", info.duration, 0.0, None, where)
            src_out = min(src_out, info.duration)
            if src_out - src_in < 0.04:
                raise StudioError(f"{where}out must be after in (source is {info.duration:.2f}s long)")
        tr_raw = s.get("transition", "cut")
        if isinstance(tr_raw, str):
            tr_raw = {"type": tr_raw}
        tr = Transition(
            type=_pick(tr_raw, "type", "cut", set(TRANSITIONS), where + "transition."),
            dur=_num(tr_raw, "dur", 0.0 if tr_raw.get("type", "cut") == "cut" else 0.4, 0.0, 3.0, where + "transition."),
        )
        if tr.type == "cut":
            tr.dur = 0.0
        punches = []
        for j, pu in enumerate(s.get("punch", []) or []):
            pw = f"{where}punch[{j}]."
            center = pu.get("center", "face")
            punches.append(Punch(
                start=_num(pu, "start", 0.0, 0.0, None, pw),
                end=_num(pu, "end", 1e9, 0.0, None, pw),
                scale=_num(pu, "scale", 1.25, 1.0, 3.0, pw),
                ease=_num(pu, "ease", 0.0, 0.0, 5.0, pw),
                center=center,
            ))
        segments.append(Segment(
            src=s["src"], path=p, kind=info.kind, src_in=src_in, src_out=src_out, speed=speed,
            fit=_pick(s, "fit", "cover", FITS, where),
            zoom=_num(s, "zoom", 1.0, 0.5, 4.0, where),
            focus=s.get("focus"),
            punches=punches,
            motion=_pick(s, "motion", "kenburns-in" if info.kind == "image" else "none", MOTIONS, where),
            motion_amount=_num(s, "motion_amount", 1.0, 0.0, 5.0, where),
            grade=s.get("grade"),
            volume=_num(s, "volume", 1.0, 0.0, 4.0, where),
            mute=bool(s.get("mute", False)) or not info.has_audio,
            audio_fade_in=_num(s, "audio_fade_in", 0.0, 0.0, 10.0, where),
            audio_fade_out=_num(s, "audio_fade_out", 0.0, 0.0, 10.0, where),
            transition=tr,
            flip=bool(s.get("flip", False)),
            reverse=bool(s.get("reverse", False)),
            frame=s.get("frame"),
            roll=_num(s, "roll", 0.0, -20.0, 20.0, where),
            index=i,
        ))
    for i in range(1, len(segments)):
        d = segments[i].transition.dur
        if d and d >= min(segments[i].duration, segments[i - 1].duration):
            raise StudioError(f"timeline[{i}].transition.dur ({d}s) must be shorter than both neighbouring segments")

    # ---- titles ---------------------------------------------------------------------------
    titles = []
    for i, t in enumerate(raw.get("titles", []) or []):
        where = f"titles[{i}]."
        if not str(t.get("text", "")).strip():
            raise StudioError(f"{where}text is required")
        start = _num(t, "start", 0.0, 0.0, None, where)
        end = _num(t, "end", start + 2.5, 0.0, None, where)
        if end <= start:
            raise StudioError(f"{where}end must be after start")
        titles.append(Title(
            text=str(t["text"]), start=start, end=end,
            style=_pick(t, "style", "headline", TITLE_STYLES, where),
            anim=_pick(t, "anim", "pop", TITLE_ANIMS, where),
            pos=t.get("pos", "center"),
            color=parse_color(t["color"]) if t.get("color") else None,
            accent=parse_color(t["accent"]) if t.get("accent") else None,
            font=t.get("font"), size=t.get("size"), box=t.get("box"), uppercase=t.get("uppercase"),
            highlight=[w.lower() for w in t.get("highlight", [])],
        ))

    overlays = []
    for i, o in enumerate(raw.get("overlays", []) or []):
        where = f"overlays[{i}]."
        start = _num(o, "start", 0.0, 0.0, None, where)
        overlays.append(Overlay(
            path=source_path(o["src"], f"overlays[{i}]"), start=start,
            end=_num(o, "end", 1e9, 0.0, None, where), pos=o.get("pos", "top-right"),
            width=_num(o, "width", 0.22, 0.01, 1.0, where), opacity=_num(o, "opacity", 1.0, 0.0, 1.0, where),
            anim=o.get("anim", "fade"), margin=_num(o, "margin", 0.05, 0.0, 0.4, where),
        ))

    captions = None
    c = raw.get("captions")
    if c:
        if c is True:
            c = {}
        where = "captions."
        captions = Captions(
            source=c.get("source", "dialogue"),
            style=_pick(c, "style", "bold-pop", CAPTION_STYLES, where),
            y=_num(c, "y", 0.70, 0.05, 0.95, where),
            size=_num(c, "size", 0.055, 0.02, 0.15, where),
            color=parse_color(c.get("color"), "#FFFFFF"),
            highlight=parse_color(c.get("highlight") or brand.get("accent"), "#FFD400"),
            max_words=int(c.get("max_words", 3)),
            uppercase=bool(c.get("uppercase", c.get("style", "bold-pop") in ("bold-pop", "neon"))),
            font=c.get("font", brand.get("caption_font", "Montserrat")),
            language=c.get("language"),
            model=c.get("model", "small"),
            remove_fillers=bool(c.get("remove_fillers", True)),
        )
        if captions.source not in ("dialogue", "voiceover"):
            captions.source = str(resolve(captions.source))

    def audio_track(a: dict, where: str, music: bool) -> AudioTrack:
        p = source_path(a["file"] if "file" in a else a["src"], where)
        return AudioTrack(
            path=p, start=_num(a, "start", 0.0, 0.0, None, where + "."),
            src_in=_num(a, "in", 0.0, 0.0, None, where + "."),
            gain_db=_num(a, "gain_db", -16.0 if music else 0.0, -60, 20, where + "."),
            fade_in=_num(a, "fade_in", 1.0 if music else 0.0, 0, 30, where + "."),
            fade_out=_num(a, "fade_out", 2.0 if music else 0.0, 0, 30, where + "."),
            loop=bool(a.get("loop", music)), duck=bool(a.get("duck", True)),
            duck_db=_num(a, "duck_db", 12.0, 0, 40, where + "."),
        )

    vo_raw = raw.get("voiceover") or []
    if isinstance(vo_raw, dict):
        vo_raw = [vo_raw]
    voiceover = [audio_track(v, f"voiceover[{i}]", False) for i, v in enumerate(vo_raw)]
    music = audio_track(raw["music"], "music", True) if raw.get("music") else None

    sfx = []
    for i, x in enumerate(raw.get("sfx", []) or []):
        where = f"sfx[{i}]."
        name = x.get("name") or x.get("file")
        if not name:
            raise StudioError(f"{where}name (built-in sound) or file is required")
        p = None
        if x.get("file"):
            p = source_path(x["file"], f"sfx[{i}]")
        elif Path(name).suffix.lower() in AUDIO_EXT:
            p = source_path(name, f"sfx[{i}]")
        sfx.append(Sfx(name=name, at=_num(x, "at", 0.0, 0.0, None, where),
                       gain_db=_num(x, "gain_db", 0.0, -60, 20, where), path=p))

    f = raw.get("finish", {}) or {}
    finish = Finish(
        vignette=_num(f, "vignette", 0.0, 0, 1, "finish."), grain=_num(f, "grain", 0.0, 0, 1, "finish."),
        sharpen=_num(f, "sharpen", 0.0, 0, 1, "finish."), letterbox=_num(f, "letterbox", 0.0, 0, 0.2, "finish."),
        fade_in=_num(f, "fade_in", 0.0, 0, 10, "finish."), fade_out=_num(f, "fade_out", 0.0, 0, 10, "finish."),
    )
    a = raw.get("audio", {}) or {}
    audio = AudioSettings(
        loudness=_num(a, "loudness", -14.0, -40, -5, "audio."), true_peak=_num(a, "true_peak", -1.0, -9, 0, "audio."),
        enhance_dialogue=bool(a.get("enhance_dialogue", True)), denoise=bool(a.get("denoise", True)),
    )

    from .grades import GRADES, is_valid_grade  # local import to avoid a cycle
    grade = raw.get("grade", "natural")
    for g in [grade, *[s.grade for s in segments if s.grade]]:
        if not is_valid_grade(g):
            raise StudioError(f"grade must be one of {sorted(GRADES)} or lut:<file.cube>, got {g!r}")

    output = resolve(raw.get("output", "out/final.mp4"))
    return Plan(
        base_dir=base_dir, width=width, height=height, fps=fps,
        background=parse_color(raw.get("background"), "#000000"),
        segments=segments, titles=titles, overlays=overlays, captions=captions,
        voiceover=voiceover, music=music, sfx=sfx, grade=grade, finish=finish, audio=audio,
        output=output, brand=brand,
    )
