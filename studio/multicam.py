"""Multicam from one camera: one locked-off take becomes a cut between several "camera angles".

Two ways in:

* **Virtual angles** (default): the same take, re-framed per shot. Shot sizes are set by how big the face
  is in frame (wide, medium, close-up, extreme close-up), plus off-centre thirds, a dutch tilt, a mirrored
  "reverse" and a slow push-in. Works best from a 4K take: every punch-in spends resolution.
* **Real angle files** (``extra``): other clips of the same moment, for example angles made by a
  generative video model from one frame, or a second phone. They are cut by timestamp against the master,
  so the room, the action and the voice stay continuous ("locked room flow").

Either way the master's sound runs underneath as one continuous track, so the cuts never touch the audio,
and the picture cuts hard on phrase ends, a fixed rhythm or the music's beat.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

from .media import StudioError, probe

# Shot sizes are face height as a fraction of the output frame's height. `step` is the size class used to
# make every cut a real change (no cutting between two nearly identical framings: a "jump" that looks
# like a mistake). `floor` keeps a minimum zoom per class when the take is already tight (a selfie).
SHOTS: dict[str, dict] = {
    "wide":          {"face": None, "frame": None,         "step": 0, "floor": 1.0,
                      "about": "Master / establishing shot: the whole take, face tracked."},
    "medium":        {"face": 0.13, "frame": [0.5, 0.40],  "step": 1, "floor": 1.2,
                      "about": "Medium shot, waist or chest up, centred: the workhorse angle."},
    "medium-left":   {"face": 0.15, "frame": [0.36, 0.40], "step": 1, "floor": 1.3,
                      "about": "Medium on the left third, looking room to the right: feels like camera B."},
    "medium-right":  {"face": 0.15, "frame": [0.64, 0.40], "step": 1, "floor": 1.3,
                      "about": "Medium on the right third: the opposite side, camera C."},
    "mirror":        {"face": 0.14, "frame": [0.42, 0.40], "step": 1, "floor": 1.25, "flip": True,
                      "about": "Mirrored medium: reads as a reverse angle. Avoid if text or logos are in shot."},
    "dutch":         {"face": 0.17, "frame": [0.5, 0.42],  "step": 1, "floor": 1.35, "roll": 9,
                      "about": "Dutch angle (tilted horizon): tension, energy, a punchline."},
    "push":          {"face": 0.12, "frame": [0.5, 0.41],  "step": 1, "floor": 1.15, "motion": "kenburns-in",
                      "about": "Slow push-in (fake dolly): builds weight under an important line."},
    "close":         {"face": 0.24, "frame": [0.5, 0.43],  "step": 2, "floor": 1.55,
                      "about": "Close-up, head and shoulders: emotion, emphasis."},
    "extreme-close": {"face": 0.42, "frame": [0.5, 0.47],  "step": 3, "floor": 2.1,
                      "about": "Extreme close-up, eyes and mouth: the one line you want remembered."},
}

DEFAULT_ORDER = ["medium", "close", "wide", "medium-left", "extreme-close", "medium-right", "dutch",
                 "close", "mirror", "push"]


def _rel(p: Path, base: Path) -> str:
    return os.path.relpath(Path(p).resolve(), base.resolve())


def cut_points(source: Path, start: float, end: float, mode: str = "phrases", min_shot: float = 1.2,
               max_shot: float = 3.5, target: float = 2.2, cache_dir: Path | None = None,
               log=print) -> list[float]:
    """Times (seconds in the source) to cut at, between start and end.

    phrases   cut where the speaker breathes or ends a sentence (from the transcript)
    every:N   a fixed rhythm, one shot every N seconds
    beats:F   on the beat of audio file F, every 2 beats (every:N beats with beats:F:N)
    """
    if mode.startswith("every:"):
        n = float(mode.split(":")[1])
        return [float(t) for t in np.arange(start + n, end - min_shot * 0.5, n)]
    if mode.startswith("beats:"):
        from .analyze import beats
        parts = mode.split(":")
        per = int(parts[2]) if len(parts) > 2 else 2
        b = beats(parts[1])["beats"]
        b = [t for t in b if start < t < end - min_shot * 0.5]
        return b[per - 1::per]
    if mode != "phrases":
        raise StudioError(f"Unknown cut mode {mode!r}: use phrases, every:N or beats:FILE")

    from .transcribe import transcribe
    words = [w for w in transcribe(source, cache_dir=cache_dir, log=log)["words"] if start <= w["s"] < end]
    if not words:
        log("  no speech found: cutting on a steady rhythm instead")
        return cut_points(source, start, end, f"every:{target}", min_shot, max_shot)
    cands = []
    for a, b in zip(words, words[1:]):
        gap = b["s"] - a["e"]
        score = gap + (0.4 if a["w"].rstrip().endswith((".", "!", "?")) else 0) + (
            0.15 if a["w"].rstrip().endswith(",") else 0)
        cands.append((round((a["e"] + b["s"]) / 2, 3), score))
    cuts, last = [], start
    while True:
        window = [(t, sc) for t, sc in cands if last + min_shot <= t <= last + max_shot]
        if not window:
            if end - last > max_shot + min_shot:          # long unbroken phrase: cut anyway
                last += target
                cuts.append(round(last, 3))
                continue
            break
        # prefer strong boundaries close to the target shot length
        t, _ = max(window, key=lambda c: c[1] - 0.15 * abs(c[0] - last - target))
        if end - t < min_shot:
            break
        cuts.append(t)
        last = t
    return cuts


def assign_angles(n: int, order: list[str] | None = None) -> list[str]:
    """Pick an angle per shot: follow the order, never repeat an angle, and only cut between angles whose
    size or position really differ (the editor's 30-degree rule, applied to virtual cameras)."""
    order = order or DEFAULT_ORDER
    for a in order:
        if a not in SHOTS and not a.startswith("file:"):
            raise StudioError(f"Unknown angle {a!r}. Angles: {', '.join(SHOTS)}")
    out: list[str] = []
    i = 0
    while len(out) < n:
        a = order[i % len(order)]
        i += 1
        if out and a == out[-1]:
            continue
        if out and a in SHOTS and out[-1] in SHOTS:
            p, q = SHOTS[out[-1]], SHOTS[a]
            same_size = p["step"] == q["step"]
            same_place = (p.get("frame") or [0.5])[0] == (q.get("frame") or [0.5])[0] and \
                p.get("roll") == q.get("roll") and p.get("flip") == q.get("flip") and \
                p.get("motion") == q.get("motion")
            if same_size and same_place and i < len(order) * 4:
                continue
        out.append(a)
    return out


def face_stats(source: Path, start: float, end: float, out_w: int, out_h: int,
               cache_dir: Path | None) -> tuple[float, float, float] | None:
    """(face height in the output frame at zoom 1, face centre x, y in the source), medians; None if no face."""
    from .faces import detect_track
    info = probe(source)
    n = max(10, int((end - start) * 5))
    tr = detect_track(source, start, end, n, cache_dir)
    if not tr.found:
        return None
    sw, sh = info.width, info.height
    cover = max(out_w / sw, out_h / sh)
    return (float(np.nanmedian(tr.size)) * sh * cover / out_h, float(np.nanmedian(tr.cx)),
            float(np.nanmedian(tr.cy)))


def _reach(target: float, face: float, src_frac: float) -> float:
    """Smallest zoom that can put a face sitting at `face` (0..1 of the source) at `target` (0..1 of the
    output) without running out of picture. `src_frac` is the visible share of the source at zoom 1."""
    if abs(target - 0.5) < 1e-3:
        return 1.0
    # visible window half-width at zoom z is src_frac/(2z); the face's offset from the window centre must be
    # (target-0.5)*src_frac/z, and the window must stay inside [0, 1]
    if target < 0.5:
        return src_frac * (1 - target) / max(1 - face, 1e-3)
    return src_frac * target / max(face, 1e-3)


def angle_segment(angle: str, src: str, s_in: float, s_out: float, face: tuple | None,
                  vis: tuple[float, float] = (1.0, 1.0)) -> dict:
    """One shot of the timeline for an angle. `face` is face_stats(); `vis` is the share of the source's
    width and height visible at zoom 1 (a landscape take in a vertical frame shows only part of its width)."""
    seg = {"src": src, "in": round(s_in, 3), "out": round(s_out, 3), "fit": "track", "mute": True}
    if angle.startswith("file:"):
        return seg
    sh = SHOTS[angle]
    zoom = 1.0
    if sh["face"]:
        zoom = max(sh["floor"], sh["face"] / face[0] if face else sh["floor"])
        if face and sh.get("frame"):
            fx = 1 - face[1] if sh.get("flip") else face[1]
            zoom = max(zoom, _reach(sh["frame"][0], fx, vis[0]), _reach(sh["frame"][1], face[2], vis[1]))
    zoom = round(min(zoom, 3.6), 3)
    if zoom != 1.0:
        seg["zoom"] = zoom
    if sh.get("frame"):
        seg["frame"] = sh["frame"]
    if sh.get("roll"):
        seg["roll"] = sh["roll"]
    if sh.get("flip"):
        seg["flip"] = True
    if sh.get("motion"):
        seg["motion"] = sh["motion"]
        seg["motion_amount"] = 2.0
    return seg


def build_plan(master: str | Path, out_plan: str | Path, *, start: float = 0.0, end: float | None = None,
               cut: str = "phrases", angles: list[str] | None = None, extra: list[str] | None = None,
               offsets: list[float] | None = None, fmt: str = "reel", grade: str | None = "natural",
               captions: bool = True, min_shot: float = 1.2, max_shot: float = 3.5, log=print) -> dict:
    """Write a render-ready plan that cuts one take between camera angles. Returns the plan dict."""
    master = Path(master)
    out_plan = Path(out_plan)
    base = out_plan.parent
    base.mkdir(parents=True, exist_ok=True)
    cache = base / "work" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    info = probe(master)
    if not info.has_video:
        raise StudioError(f"{master} has no picture")
    end = min(end or info.duration, info.duration)
    if end - start < min_shot:
        raise StudioError("The take is too short to cut")

    sources = {"cam": _rel(master, base)}
    extra = extra or []
    offsets = offsets or [0.0] * len(extra)
    for j, f in enumerate(extra):
        sources[f"cam{j + 2}"] = _rel(Path(f), base)
    if extra:
        order = angles or ["cam"] + [f"cam{j + 2}" for j in range(len(extra))]
        order = [a if a.startswith("file:") or a in SHOTS else f"file:{a}" for a in order]
    else:
        order = angles or DEFAULT_ORDER

    cuts = cut_points(master, start, end, cut, min_shot, max_shot, cache_dir=cache, log=log)
    bounds = [start, *cuts, end]
    shots = assign_angles(len(bounds) - 1, order)

    W, H = {"reel": (1080, 1920), "square": (1080, 1080), "feed": (1080, 1350),
            "landscape": (1920, 1080)}.get(fmt, (1080, 1920))
    fh = face_stats(master, start, end, W, H, cache)
    cover = max(W / info.width, H / info.height)
    vis = (W / (info.width * cover), H / (info.height * cover))
    if fh is None:
        log("  no face found: angles frame the centre of the picture")

    timeline = []
    for a, s_in, s_out in zip(shots, bounds, bounds[1:]):
        if a.startswith("file:"):
            key = a[5:]
            off = 0.0 if key == "cam" else offsets[int(key[3:]) - 2]
            seg = angle_segment(a, key, s_in + off, s_out + off, fh, vis)
        else:
            seg = angle_segment(a, "cam", s_in, s_out, fh, vis)
        seg["_angle"] = a.replace("file:", "")
        timeline.append(seg)

    plan = {
        "_about": f"Multicam from one take: {len(timeline)} shots, cut on {cut}. Sound is the master take, "
                  "continuous under every cut.",
        "format": fmt,
        "sources": sources,
        "timeline": timeline,
        "audio": {"loudness": -14, "enhance_dialogue": True},
        "output": "out/multicam.mp4",
    }
    if grade:
        plan["grade"] = grade
    if info.has_audio:
        plan["voiceover"] = [{"file": "cam", "in": round(start, 3), "start": 0}]
        if captions:
            plan["captions"] = {"source": "voiceover", "style": "bold-pop", "max_words": 3}
    big = max((s.get("zoom", 1) for s in timeline), default=1)
    res = min(info.width, info.height) / min(W, H)
    if big > res * 1.6:
        log(f"  note: the tightest angle zooms {big:.1f}x into a {info.width}x{info.height} take; "
            "film in 4K for sharp close-ups")
    out_plan.write_text(json.dumps(plan, indent=2))
    return plan


def angle_sheet(master: str | Path, out: str | Path, at: float = 0.0, angles: list[str] | None = None,
                fmt: str = "reel", log=print) -> Path:
    """One frame of the take shown through every angle, labelled: the "angle sheet" to pick shots from."""
    from PIL import Image, ImageDraw
    from .media import font_file
    from .render import render
    import subprocess
    import tempfile

    angles = angles or list(SHOTS)
    master = Path(master).resolve()
    out = Path(out)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        info = probe(master)
        at = min(at, max(0.0, info.duration - 0.5))
        W, H = {"reel": (1080, 1920), "square": (1080, 1080), "feed": (1080, 1350),
                "landscape": (1920, 1080)}.get(fmt, (1080, 1920))
        fh = face_stats(master, at, min(info.duration, at + 2), W, H, td)
        cover = max(W / info.width, H / info.height)
        vis = (W / (info.width * cover), H / (info.height * cover))
        dur = 0.4
        tl = [angle_segment(a, "cam", at, at + dur, fh, vis) for a in angles]
        for s in tl:
            s.pop("motion", None)
        plan = {"format": fmt, "sources": {"cam": str(master)}, "timeline": tl, "output": str(td / "a.mp4")}
        (td / "plan.json").write_text(json.dumps(plan))
        clip = render(td / "plan.json", draft=True, log=lambda *a, **k: None)
        tiles = []
        for i, a in enumerate(angles):
            png = td / f"{i}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{i * dur + dur / 2:.3f}", "-i",
                            str(clip), "-frames:v", "1", str(png)], check=True)
            tiles.append((a, Image.open(png).convert("RGB")))
    tw = 300
    th = int(tw * tiles[0][1].height / tiles[0][1].width)
    cols = min(len(tiles), 5 if fmt == "reel" else 3)
    rows = (len(tiles) + cols - 1) // cols
    pad, lab = 16, 44
    sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + lab + pad) + pad), (18, 18, 20))
    f = __import__("PIL.ImageFont", fromlist=["truetype"]).truetype(str(font_file("manrope")), 22)
    d = ImageDraw.Draw(sheet)
    for k, (a, im) in enumerate(tiles):
        x = pad + (k % cols) * (tw + pad)
        y = pad + (k // cols) * (th + lab + pad)
        sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x + 2, y + th + 8), f"{k + 1}  {a}", fill=(235, 235, 240), font=f)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)
    return out
