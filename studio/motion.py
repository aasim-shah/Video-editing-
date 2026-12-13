"""Motion-graphics scenes: 3D phone mockups, kinetic type, logo reveals, brand backgrounds.

The kind of shots agencies build in After Effects for app promos, rendered here frame by frame with
numpy + OpenCV and written straight to video. A scene is a JSON file:

    {"size": [1080, 1920], "fps": 30, "dur": 2.5,
     "bg": {"type": "glow", "base": "#F4F5FC", "glows": [["#FF6A32", 0.1, 0.05, 0.75], ...]},
     "layers": [
       {"type": "video", "file": "out/selfie.mp4", "in": 0, "keys": [{"t": 0, "scale": 1}, ...]},
       {"type": "phone", "screens": [["raw/a.png", 0], ["raw/b.png", 1.25]],
        "keys": [{"t": 0, "x": 0.5, "y": 1.5, "pitch": 40}, {"t": 0.6, "y": 0.62, "pitch": 6, "ease": "expo"}]},
       {"type": "text", "lines": ["Every photo.", "One private place."], "accent": ["private"],
        "at": 0.15, "out": 2.3, "x": 0.5, "y": 0.17, "size": 0.07, "anim": "rise"},
       {"type": "image", "file": "raw/icon.png", "width": 0.3, "keys": [...]}
     ]}

    studio motion scene.json out.mp4

Positions are fractions of the frame, `z` is depth in frame-widths (positive = further away), angles are
degrees. Keys ease into each keyframe with that keyframe's `ease`: linear, inout, expo (fast, then a long
settle: the "pro" move), back (overshoots, then settles), out.
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .media import FONTS_DIR, StudioError, probe, to_sdr_filters, TO_BT709

EASE = {
    "linear": lambda u: u,
    "inout": lambda u: u * u * (3 - 2 * u),
    "out": lambda u: 1 - (1 - u) ** 3,
    "in": lambda u: u ** 3,
    "expo": lambda u: 1.0 if u >= 1 else 1 - 2 ** (-10 * u),
    "back": lambda u: 1 + 2.70158 * (u - 1) ** 3 + 1.70158 * (u - 1) ** 2,
}
DEFAULTS = {"x": 0.5, "y": 0.5, "z": 0.0, "scale": 1.0, "yaw": 0.0, "pitch": 0.0, "roll": 0.0,
            "opacity": 1.0, "blur": 0.0, "zoomblur": 0.0}


def hex_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def keyed(keys: list[dict], t: float) -> dict:
    """Interpolate keyframes at time t (seconds, scene-relative).

    Like After Effects: a property left out of a keyframe keeps its value from the keyframe before (its default
    before the first), so {"t": 1, "scale": 1.1}, {"t": 1.4, "scale": 1.7, "zoomblur": 0.3} ramps zoomblur 0 -> 0.3.
    """
    out = dict(DEFAULTS)
    if not keys:
        return out
    keys = sorted(keys, key=lambda k: k["t"])
    props = {p for k in keys for p in k if p not in ("t", "ease")}
    full, cur = [], {p: DEFAULTS.get(p, 0.0) for p in props}
    for k in keys:
        cur = {**cur, **{p: k[p] for p in props if p in k}}
        full.append((k["t"], k.get("ease", "inout"), dict(cur)))
    if t <= full[0][0]:
        out.update(full[0][2])
        return out
    out.update(full[-1][2])
    for (ta, _, va), (tb, eb, vb) in zip(full, full[1:]):
        if ta <= t <= tb:
            e = EASE[eb]((t - ta) / max(tb - ta, 1e-6))
            out.update({p: va[p] + (vb[p] - va[p]) * e for p in props})
            break
    return out


def _font(size: int, weight: int = 800) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTS_DIR / "Manrope-Variable.ttf"), size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def _rgba(path: str | Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGBA"), np.float32) / 255


def _over(dst: np.ndarray, src: np.ndarray, alpha: np.ndarray) -> None:
    """In-place alpha-over of src (h,w,3) with alpha (h,w,1) onto dst."""
    dst *= 1 - alpha
    dst += src * alpha


# ---------------------------------------------------------------- backgrounds

def background(spec: dict, W: int, H: int, t: float) -> np.ndarray:
    kind = spec.get("type", "glow")
    if kind == "solid":
        return np.broadcast_to(hex_rgb(spec.get("color", "#000000")), (H, W, 3)).copy()
    if kind == "studio":     # seamless white cyclorama: bright centre, soft falloff, a hint of floor
        top, floor = hex_rgb(spec.get("color", "#F7F7F5")), hex_rgb(spec.get("floor", "#E6E6E3"))
        yy, xx = np.mgrid[0:H:4, 0:W:4].astype(np.float32)
        v = np.clip((yy / H - 0.55) / 0.45, 0, 1)[..., None]
        r = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H * 0.4) / H) ** 2)[..., None]
        small = top * (1 - v) + floor * v
        small = small * (1 - 0.16 * np.clip(r - 0.25, 0, 1))
        return cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC)
    base = hex_rgb(spec.get("base", "#F4F5FC"))
    img = np.broadcast_to(base, (H, W, 3)).copy()
    yy, xx = np.mgrid[0:H:4, 0:W:4].astype(np.float32)
    small = np.broadcast_to(base, yy.shape + (3,)).copy()
    for i, (col, gx, gy, rad) in enumerate(spec.get("glows", [])):
        drift = spec.get("drift", 0.03)
        cx = (gx + drift * math.sin(t * 0.7 + i * 2.1)) * W
        cy = (gy + drift * math.cos(t * 0.5 + i * 1.3)) * H
        d2 = ((xx - cx) ** 2 + (yy - cy) ** 2) / (rad * W) ** 2
        a = np.exp(-d2 * 2.2)[..., None] * spec.get("strength", 0.85)
        small = small * (1 - a) + hex_rgb(col) * a
    img = cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC)
    return img


# ---------------------------------------------------------------- phone

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}


class Screen:
    """What a phone shows from time `at`: a still, a long capture that scrolls, or a screen recording."""

    def __init__(self, spec, sw: int, sh: int, fps: float):
        if isinstance(spec, (list, tuple)):
            spec = {"file": spec[0], "at": spec[1]}
        self.at = float(spec.get("at", 0))
        self.scroll = spec.get("scroll", [])          # [[t, fraction 0..1 of the overflow], ...]
        self.video_in = float(spec.get("in", 0))
        path = Path(spec["file"])
        self.frames = None
        if path.suffix.lower() in VIDEO_EXT:
            info = probe(path)
            vf = to_sdr_filters(info) + [f"fps={fps}", f"scale={sw}:{sh}:force_original_aspect_ratio=increase",
                                           f"crop={sw}:{sh}", "format=rgba"]
            raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(self.video_in), "-i", str(path),
                                  "-vf", ",".join(vf), "-f", "rawvideo", "-"], capture_output=True).stdout
            self.frames = np.frombuffer(raw, np.uint8).reshape(-1, sh, sw, 4)
            self.fps = fps
        else:
            im = Image.open(path).convert("RGBA")
            h = max(sh, int(round(sw * im.height / im.width)))
            self.img = np.asarray(im.resize((sw, h), Image.LANCZOS), np.float32) / 255
        self.sw, self.sh = sw, sh

    def at_time(self, t: float):
        """(cache key, RGBA float array) at scene time t."""
        if self.frames is not None:
            i = int(np.clip((t - self.at) * self.fps, 0, len(self.frames) - 1)) if len(self.frames) else 0
            return ("v", i), self.frames[i].astype(np.float32) / 255
        over = self.img.shape[0] - self.sh
        frac = keyed([{"t": k[0], "x": k[1], "ease": "inout"} for k in self.scroll], t - self.at)["x"] \
            if self.scroll else 0.0
        off = int(round(np.clip(frac, 0, 1) * over))
        return ("i", off), self.img[off:off + self.sh]


class Phone:
    """An iPhone-like device: rounded black body, thin rim, dynamic island, glass sheen, tap ripples."""

    def __init__(self, width_px: int, screens: list, colour: str = "#16171B", fps: float = 30,
                 aspect: float | None = None, taps: list | None = None):
        self.sw = int(width_px)
        if aspect is None:
            first = screens[0][0] if isinstance(screens[0], (list, tuple)) else screens[0]["file"]
            if Path(first).suffix.lower() in VIDEO_EXT:
                i = probe(first)
                w, h = i.display_size if hasattr(i, "display_size") else (i.width, i.height)
            else:
                w, h = Image.open(first).size
            aspect = h / w if h / w <= 2.4 else 2.165     # taller than a phone: it scrolls
        self.sh = int(self.sw * aspect)
        self.bez = max(6, int(self.sw * 0.035))
        self.bw, self.bh = self.sw + 2 * self.bez, self.sh + 2 * self.bez
        self.screens = [Screen(sp, self.sw, self.sh, fps) for sp in screens]
        self.taps = taps or []                         # [[t, x, y], ...] in screen fractions
        self.body = self._body(colour)
        self._cache: dict = {}
        self._build_overlays()

    def _body(self, colour: str) -> np.ndarray:
        k = 3
        W, H, r = self.bw * k, self.bh * k, int(self.bw * 0.15 * k)
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        c = tuple(int(v * 255) for v in hex_rgb(colour))
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=r, fill=c + (255,))
        d.rounded_rectangle([2 * k, 2 * k, W - 1 - 2 * k, H - 1 - 2 * k], radius=r - 2 * k,
                            outline=(120, 122, 130, 255), width=max(2, k * 2))   # titanium rim
        return np.asarray(img.resize((self.bw, self.bh), Image.LANCZOS), np.float32) / 255

    def _build_overlays(self) -> None:
        k = 3
        m = Image.new("L", (self.sw * k, self.sh * k), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, self.sw * k - 1, self.sh * k - 1],
                                            radius=int(self.sw * 0.12 * k), fill=255)
        self._mask = np.asarray(m.resize((self.sw, self.sh), Image.LANCZOS), np.float32)[..., None] / 255
        isl = Image.new("RGBA", (self.sw, self.sh), (0, 0, 0, 0))
        iw, ih = int(self.sw * 0.3), int(self.sw * 0.085)
        ImageDraw.Draw(isl).rounded_rectangle([(self.sw - iw) // 2, int(self.sw * 0.03), (self.sw + iw) // 2,
                                               int(self.sw * 0.03) + ih], radius=ih // 2, fill=(5, 5, 7, 255))
        self._island = np.asarray(isl, np.float32) / 255
        yy, xx = np.mgrid[0:self.sh, 0:self.sw].astype(np.float32)
        diag = (xx / self.sw + yy / self.sh * 0.6)
        self._sheen = (np.clip(1 - np.abs(diag - 0.55) / 0.25, 0, 1) ** 2 * 0.07)[..., None]

    def _tap_state(self, t: float):
        return tuple((i, round(min((t - tt) / 0.5, 1), 2)) for i, (tt, _, _) in enumerate(self.taps)
                     if 0 <= t - tt < 0.5)

    def texture(self, t: float, swap: float = 0.32) -> np.ndarray:
        """RGBA texture of the whole device at time t (screen slides to the next one on its time)."""
        idx = max(i for i, sc in enumerate(self.screens) if sc.at <= t or i == 0)
        p = 1.0 if idx == 0 else min(1.0, (t - self.screens[idx].at) / swap)
        ck, cur = self.screens[idx].at_time(t)
        pk, prev = (None, None)
        if p < 1.0:
            pk, prev = self.screens[idx - 1].at_time(t)
        taps = self._tap_state(t)
        key = (idx, round(p, 3), ck, pk, taps)
        if key in self._cache:
            return self._cache[key]
        scr = cur
        if p < 1.0:
            off = int(EASE["expo"](p) * self.sw)
            scr = np.zeros_like(prev)
            scr[:, : self.sw - off] = prev[:, off:]
            scr[:, self.sw - off:] = cur[:, : off]
        scr = scr.copy()
        for i, u in taps:                         # finger tap: a press dot and an expanding ring
            _, tx, ty = self.taps[i]
            c = (int(tx * self.sw), int(ty * self.sh))
            ov = np.zeros((self.sh, self.sw), np.float32)
            r = int(self.sw * (0.035 + 0.09 * EASE["out"](u)))
            cv2.circle(ov, c, r, 1.0, max(2, int(self.sw * 0.012)), lineType=cv2.LINE_AA)
            dot = np.zeros_like(ov)
            cv2.circle(dot, c, int(self.sw * 0.045 * (1 - 0.25 * min(u * 3, 1))), 1.0, -1, lineType=cv2.LINE_AA)
            a = (ov * 0.75 + dot * 0.35) * (1 - u)
            scr[..., :3] = scr[..., :3] * (1 - a[..., None]) + np.float32([1, 1, 1]) * a[..., None] * 0.97
        tex = self.body.copy()
        b = self.bez
        a = scr[..., 3:4] * self._mask
        region = tex[b:b + self.sh, b:b + self.sw]
        region[..., :3] = region[..., :3] * (1 - a) + scr[..., :3] * a
        region[..., :3] += self._sheen * self._mask
        ia = self._island[..., 3:4]
        region[..., :3] = region[..., :3] * (1 - ia) + self._island[..., :3] * ia
        np.clip(tex, 0, 1, out=tex)
        if len(self._cache) > 48:
            self._cache.clear()
        self._cache[key] = tex
        return tex


def shake(s: dict, hits: list, t: float) -> dict:
    """Add a decaying camera shake to a layer state. hits: [[time, amount], ...] (amount ~0.5-2)."""
    for t0, amp in hits:
        u = t - t0
        if 0 <= u < 0.6:
            d = amp * math.exp(-u * 9)
            s = dict(s)
            s["x"] += 0.006 * d * math.sin(u * 83 + t0)
            s["y"] += 0.006 * d * math.sin(u * 71 + 1.7 + t0)
            s["roll"] += 0.8 * d * math.sin(u * 59 + 0.3)
    return s


def project(w: float, h: float, s: dict, W: int, H: int) -> np.ndarray:
    """Corners of a w x h plane after scale/rotation/translation, perspective-projected to the frame."""
    f = 2.4 * W
    yaw, pitch, roll = (math.radians(s[k]) for k in ("yaw", "pitch", "roll"))
    sc = s["scale"]
    pts = np.array([[-w / 2, -h / 2, 0], [w / 2, -h / 2, 0], [w / 2, h / 2, 0], [-w / 2, h / 2, 0]],
                   np.float64) * sc
    Rz = np.array([[math.cos(roll), -math.sin(roll), 0], [math.sin(roll), math.cos(roll), 0], [0, 0, 1]])
    Ry = np.array([[math.cos(yaw), 0, math.sin(yaw)], [0, 1, 0], [-math.sin(yaw), 0, math.cos(yaw)]])
    Rx = np.array([[1, 0, 0], [0, math.cos(pitch), -math.sin(pitch)], [0, math.sin(pitch), math.cos(pitch)]])
    pts = pts @ (Rx @ Ry @ Rz).T
    pts += np.array([(s["x"] - 0.5) * W, (s["y"] - 0.5) * H, s["z"] * W])
    z = f + pts[:, 2]
    return np.stack([W / 2 + f * pts[:, 0] / z, H / 2 + f * pts[:, 1] / z], 1).astype(np.float32)


def framing_issues(layers: list, W: int, H: int, dur: float, tol: float = -0.012) -> list[dict]:
    """Phones, windows and cards that sit cut off by the frame edge once they have settled.

    Moving through the edge (flying in or out) is fine; resting half outside the frame reads as a mistake
    on a phone, and so does touching it: resting layers keep a margin of at least 1.2% of the width (tol).
    A layer that is meant to bleed off (a colour wipe, a deliberate peek) sets "bleed": true."""
    issues = []
    for kind, obj, L in layers:
        if kind not in ("phone", "image") or L.get("bleed"):
            continue
        th, tw = (obj.bh, obj.bw) if kind == "phone" else obj.shape[:2]
        keys = L.get("keys", [])
        t0, t1 = L.get("from", 0.0), min(L.get("to", dur), dur)
        worst = None
        for lt in np.arange(0.0, max(t1 - t0, 0.0), 1 / 15):
            st = keyed(keys, lt)
            if st["opacity"] < 0.5:
                continue
            a, b = project(tw, th, st, W, H), project(tw, th, keyed(keys, lt + 0.1), W, H)
            if float(np.abs(b - a).max()) > 0.02 * W:          # still flying: not resting yet
                continue
            x0, y0 = a.min(0)
            x1, y1 = a.max(0)
            if x1 < 0 or y1 < 0 or x0 > W or y0 > H:            # fully off-frame (parked before entering)
                continue
            over = {"left": -x0, "right": x1 - W, "top": -y0, "bottom": y1 - H}
            edge, px = max(over.items(), key=lambda kv: kv[1])
            if px > tol * W and (worst is None or px > worst["px"]):
                worst = {"layer": Path(L.get("file", "phone")).name, "t": round(float(t0 + lt), 2),
                         "edge": edge, "px": int(px), "share": round(float(px / (x1 - x0 if edge in ("left", "right")
                                                                                 else y1 - y0)), 2)}
        if worst:
            issues.append(worst)
    return issues


def draw_plane(canvas: np.ndarray, tex: np.ndarray, s: dict, shadow: float = 0.28) -> None:
    H, W = canvas.shape[:2]
    h, w = tex.shape[:2]
    dst = project(w, h, s, W, H)
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    M = cv2.getPerspectiveTransform(src, dst)
    x0, y0 = np.floor(dst.min(0)).astype(int) - 60
    x1, y1 = np.ceil(dst.max(0)).astype(int) + 90
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    if x1 <= x0 or y1 <= y0:
        return
    T = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64) @ M
    warped = cv2.warpPerspective(tex, T, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR,
                                 borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    a = warped[..., 3:4] * s["opacity"]
    roi = canvas[y0:y1, x0:x1]
    if shadow > 0:   # soft contact shadow, offset down
        sh = cv2.GaussianBlur(warped[..., 3], (0, 0), max(4, (x1 - x0) * 0.04))
        off = int((x1 - x0) * 0.05)
        sa = np.zeros_like(sh)
        sa[off:] = sh[:-off] if off else sh
        _over(roi, np.zeros(3, np.float32), (sa * shadow * s["opacity"])[..., None])
    _over(roi, warped[..., :3], a)


# ---------------------------------------------------------------- text

def _text_layer(spec: dict, W: int, H: int):
    """Pre-render each word of each line; return a draw(canvas, t) function."""
    size = int(spec.get("size", 0.07) * H * 0.56)
    font = _font(size, spec.get("weight", 800))
    colour = spec.get("color", "#14151A")
    accent = spec.get("accent_color", "#FF4C00")
    accents = {a.lower().strip(".,!?") for a in spec.get("accent", [])}
    box = spec.get("box")              # e.g. "#FF4C00": each word on a pill
    shadow = spec.get("shadow", 0.0)
    gap = int(size * spec.get("gap", 0.0))
    ascent, descent = font.getmetrics()
    lh = int((ascent + descent) * 1.02)
    pad = int(size * 0.24) if box else int(size * 0.1)
    words = []   # (img rgba float, x, y, order)
    order = 0
    total_h = (lh + 2 * pad) * len(spec["lines"]) - (pad if box else 2 * pad) * (len(spec["lines"]) - 1)
    y = int(spec.get("y", 0.2) * H - total_h / 2)
    per_line = spec.get("per", "line" if box else "word") == "line"

    def unit(tokens: list[str]) -> np.ndarray:
        """Render tokens (one word, or a whole line) on one transparent tile, all on one baseline."""
        text = " ".join(tokens)
        width = int(font.getlength(text))
        iw, ih = width + 2 * pad, lh + 2 * pad
        im = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        if box:
            ImageDraw.Draw(im).rounded_rectangle([0, 0, iw - 1, ih - 1], radius=int(size * 0.26),
                                                 fill=tuple(int(v * 255) for v in hex_rgb(box)) + (255,))
        base_y = pad + ascent + (lh - ascent - descent) // 2
        layers = [(0, 0, None)] if not shadow else [(0, int(size * 0.06), "shadow"), (0, 0, None)]
        for dx, dy, kind in layers:
            tile = Image.new("RGBA", im.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(tile)
            x = pad
            for tk in tokens:
                col = accent if tk.lower().strip(".,!?") in accents else colour
                fill = (0, 0, 0, int(255 * shadow)) if kind else tuple(int(v * 255) for v in hex_rgb(col)) + (255,)
                d.text((x + dx, base_y + dy), tk, font=font, fill=fill, anchor="ls")
                x += font.getlength(tk + " ")
            if kind:
                tile = tile.filter(ImageFilter.GaussianBlur(size * 0.12))
            im = Image.alpha_composite(im, tile)
        return np.asarray(im, np.float32) / 255

    for line in spec["lines"]:
        parts = line.split()
        imgs = [unit(parts)] if per_line else [unit([wd]) for wd in parts]
        line_w = sum(i.shape[1] for i in imgs) + gap * (len(imgs) - 1)
        if not per_line and not box:
            gap_px = int(font.getlength(" ")) - 2 * pad + gap
            line_w = sum(i.shape[1] for i in imgs) + gap_px * (len(imgs) - 1)
        else:
            gap_px = gap
        x = int(spec.get("x", 0.5) * W - line_w / 2) if spec.get("align", "center") == "center" \
            else int(spec.get("x", 0.08) * W)
        # A word popping on its own may overshoot into at most a quarter of the space on each side, so the space
        # still reads mid-bounce (a big accent word at 110% otherwise swallows it: "onpaper?").
        ink_gap = font.getlength(" ") + gap
        for im in imgs:
            cap = 1 + 0.5 * ink_gap / max(im.shape[1] - 2 * pad, 1) if len(imgs) > 1 else 9.0
            words.append((im, x, y, order, cap))
            x += im.shape[1] + gap_px
            order += 1
        y += lh + 2 * pad - (pad if box else 2 * pad)
    at, out = spec.get("at", 0.0), spec.get("out", 1e9)
    stagger, dur = spec.get("stagger", 0.07), spec.get("dur", 0.5)
    anim = spec.get("anim", "rise")

    def draw(canvas: np.ndarray, t: float) -> None:
        if t < at or t > out + 0.4:
            return
        for im, x, y, k, cap in words:
            u = (t - at - k * stagger) / dur
            if u <= 0:
                continue
            e = EASE["expo"](min(u, 1))
            ex = 0.0 if t <= out else EASE["inout"](min((t - out) / 0.3, 1))
            h, w = im.shape[:2]
            alpha = 1.0
            if anim == "rise":          # slides up from behind an invisible line, like a mask reveal
                # boxed lines leave with a quick fade (a box sliding behind its mask reads as stray bars)
                dy = int(round((1 - e) * h * 1.02 - (0 if box else ex * h * 1.02)))
                if box:
                    alpha = 1 - ex
                src = im
                top = y + dy
                clip0, clip1 = y, y + h
                a0, a1 = max(top, clip0, 0), min(top + h, clip1, canvas.shape[0])
                if a1 <= a0:
                    continue
                src = im[a0 - top:a1 - top]
                yy = a0
            elif anim == "pop":
                sc = max(0.01, min(EASE["back"](min(u * 1.2, 1)), cap) * (1 - ex))
                src = cv2.resize(im, (max(1, int(w * sc)), max(1, int(h * sc))), interpolation=cv2.INTER_AREA)
                yy, x = y + (h - src.shape[0]) // 2, x + (w - src.shape[1]) // 2
            else:                        # fade
                src, yy = im, y
                alpha = min(1, u * 2) * (1 - ex)
            sh_, sw_ = src.shape[:2]
            x0, y0 = max(x, 0), max(yy, 0)
            x1, y1 = min(x + sw_, canvas.shape[1]), min(yy + sh_, canvas.shape[0])
            if x1 <= x0 or y1 <= y0:
                continue
            s = src[y0 - yy:y1 - yy, x0 - x:x1 - x]
            _over(canvas[y0:y1, x0:x1], s[..., :3], s[..., 3:4] * alpha)
    return draw


# ---------------------------------------------------------------- video

_SEGMENTER = None


def person_mask(rgb: np.ndarray) -> np.ndarray:
    """Soft person matte (H, W) in 0..1 from Google's MediaPipe selfie segmenter (Apache-2.0)."""
    global _SEGMENTER
    if _SEGMENTER is None:
        try:
            import mediapipe as mp
            from mediapipe.tasks.python import BaseOptions, vision
        except ImportError as e:
            raise StudioError("Person cut-outs need MediaPipe: bash scripts/setup.sh --full") from e
        model = FONTS_DIR.parent.parent / "models" / "selfie_segmenter.tflite"
        if not model.exists():
            raise StudioError(f"Missing {model}: run bash scripts/setup.sh --full")
        _SEGMENTER = (mp, vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=str(model)), output_confidence_masks=True,
            output_category_mask=False)))
    mp, seg = _SEGMENTER
    img = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
    res = seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img)))
    return res.confidence_masks[0].numpy_view()[..., 0].astype(np.float32)


def person_mask_hd(rgb: np.ndarray) -> np.ndarray:
    """Person matte with a sharper head. The segmenter squeezes the whole frame into 256x256, so a 1080-wide
    head gets about 100 pixels of detail; a second pass on a square around the head gives it 2-3x more,
    which is where the edge is looked at (hair, cap, ears). The two passes are blended with a soft window."""
    H, W = rgb.shape[:2]
    m = person_mask(rgb)
    rows = np.where((m > 0.5).sum(1) > W * 0.02)[0]
    if not len(rows):
        return m
    top = int(rows[0])
    band = m[top: top + max(8, W // 4)] > 0.5
    cols = np.where(band.any(0))[0]
    cx = int(cols.mean()) if len(cols) else W // 2
    size = int(min(W, H) * 0.8)
    x0 = int(np.clip(cx - size // 2, 0, W - size))
    y0 = int(np.clip(top - size * 0.12, 0, H - size))
    head = person_mask(np.ascontiguousarray(rgb[y0:y0 + size, x0:x0 + size]))
    head = cv2.resize(head, (size, size), interpolation=cv2.INTER_LINEAR)
    win = np.ones((size, size), np.float32)
    f = size // 6                                         # feather the inner edges of the window
    ramp = np.linspace(0, 1, f, dtype=np.float32)
    if y0 + size < H:
        win[-f:] *= ramp[::-1, None]
    if x0 > 0:
        win[:, :f] *= ramp[None]
    if x0 + size < W:
        win[:, -f:] *= ramp[None, ::-1]
    roi = m[y0:y0 + size, x0:x0 + size]
    m[y0:y0 + size, x0:x0 + size] = roi * (1 - win) + head * win
    return m


def _box(x: np.ndarray, r: int) -> np.ndarray:
    return cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1), borderType=cv2.BORDER_REFLECT)


def _guided(guide: np.ndarray, p: np.ndarray, r: int, eps: float) -> np.ndarray:
    """Colour guided filter (He et al.): reshapes a coarse matte so its edge follows the real edges of the
    picture (hair, cap brim, shirt) instead of the segmenter's 256-pixel blur. Runs at half size for speed."""
    H, W = p.shape
    s = 2
    I = cv2.resize(guide, (W // s, H // s), interpolation=cv2.INTER_AREA)
    q = cv2.resize(p, (W // s, H // s), interpolation=cv2.INTER_AREA)
    r = max(1, r // s)
    mI = _box(I, r)
    mp = _box(q, r)
    cov = _box(I * q[..., None], r) - mI * mp[..., None]
    var = np.empty(I.shape[:2] + (3, 3), np.float32)
    for i in range(3):
        for j in range(i, 3):
            v = _box(I[..., i] * I[..., j], r) - mI[..., i] * mI[..., j]
            var[..., i, j] = var[..., j, i] = v
    var += np.eye(3, dtype=np.float32) * eps
    a = np.linalg.solve(var, cov[..., None])[..., 0]
    b = mp - (a * mI).sum(-1)
    a = cv2.resize(_box(a, r), (W, H), interpolation=cv2.INTER_LINEAR)
    b = cv2.resize(_box(b, r), (W, H), interpolation=cv2.INTER_LINEAR)
    return np.clip((a * guide).sum(-1) + b, 0, 1)


def refine_matte(rgb: np.ndarray, coarse: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Turn the segmenter's soft, low-resolution matte into a crisp one, and clean the colour fringe.

    1. guided filter snaps the matte to the picture's own edges;
    2. a steep curve makes the edge sharp (about 1-2 px of anti-aliasing, like a pro rotoscope);
    3. colour decontamination: edge pixels still carry some of the old background, which reads as a
       dark or grey halo on a white backdrop, so they take the colour of the person just inside the edge.
    Returns (alpha, cleaned rgb)."""
    H, W = coarse.shape
    a = _guided(rgb, coarse, r=max(4, W // 180), eps=1e-4)
    a = np.clip((a - 0.38) / 0.24, 0, 1)
    a = a * a * (3 - 2 * a)                                   # smoothstep: crisp but not jagged
    core = (a > 0.97).astype(np.float32)
    k = max(3, W // 200) | 1
    num = cv2.GaussianBlur(rgb * core[..., None], (0, 0), k)
    den = cv2.GaussianBlur(core, (0, 0), k)[..., None]
    inside = np.where(den > 1e-3, num / np.maximum(den, 1e-3), rgb)
    w = np.clip((a - 0.55) / 0.4, 0, 1)[..., None]
    return a, rgb * w + inside * (1 - w)


class VideoLayer:
    """Footage in a scene: full frame, inside a box (split screens, picture-in-picture), or cut out
    (`matte`: the person only, over whatever is drawn below, so text can sit behind them)."""

    def __init__(self, spec: dict, W: int, H: int, fps: float, dur: float, base: Path):
        path = (base / spec["file"]).resolve()
        info = probe(path)
        self.box = spec.get("box")                       # [x, y, w, h] fractions of the frame
        if self.box:
            self.bx, self.by = int(self.box[0] * W), int(self.box[1] * H)
            vw, vh = int(self.box[2] * W), int(self.box[3] * H)
        else:
            vw, vh = W, H
        vf = to_sdr_filters(info) + [f"fps={fps}", f"scale={vw}:{vh}:force_original_aspect_ratio=increase",
                                       f"crop={vw}:{vh}", "format=rgb24"]
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", str(spec.get("in", 0)), "-i", str(path),
               "-t", str(dur + 1), "-vf", ",".join(vf), "-f", "rawvideo", "-"]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        self.W, self.H = vw, vh
        self.last = np.zeros((vh, vw, 3), np.float32)
        self.keys = spec.get("keys", [])
        self.hits = spec.get("shake", [])
        self.vignette = float(spec.get("vignette", 0))
        self.matte = bool(spec.get("matte"))
        self.shadow = float(spec.get("shadow", 0.18))
        self.sharpen = float(spec.get("sharpen", 0.5 if spec.get("matte") else 0))  # crisp cut-outs pop
        self.outline = spec.get("outline")               # e.g. ["#FFFFFF", 0.012]: sticker-style stroke
        self.radius = float(spec.get("radius", 0.04))
        self._mask = None
        # Where the person runs off the source frame (shoulders, chest) the cut would show a straight edge once
        # scaled down: fade the matte out towards the frame's sides and bottom.
        fade = float(spec.get("edge_fade", 0.05))
        yy, xx = np.mgrid[0:vh, 0:vw].astype(np.float32)
        side = np.clip(np.minimum(xx, vw - 1 - xx) / max(fade * vw, 1), 0, 1)
        bottom = np.clip((vh - 1 - yy) / max(fade * 1.6 * vh, 1), 0, 1)
        self.edge = (side * bottom) ** 1.5 if fade > 0 else np.ones((vh, vw), np.float32)
        if self.vignette:
            yy, xx = np.mgrid[0:vh, 0:vw].astype(np.float32)
            r = np.sqrt(((xx - vw / 2) / (vw / 2)) ** 2 + ((yy - vh * 0.42) / (vh / 2)) ** 2)
            self.vmask = (1 - self.vignette * np.clip((r - 0.35) / 0.9, 0, 1) ** 1.6)[..., None]
        if self.box:
            k = 2
            m = Image.new("L", (vw * k, vh * k), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, vw * k - 1, vh * k - 1], radius=int(self.radius * W * k),
                                                fill=255)
            self.boxmask = np.asarray(m.resize((vw, vh), Image.LANCZOS), np.float32)[..., None] / 255

    def frame(self) -> np.ndarray:
        raw = self.p.stdout.read(self.W * self.H * 3)
        if len(raw) == self.W * self.H * 3:
            self.last = np.frombuffer(raw, np.uint8).reshape(self.H, self.W, 3).astype(np.float32) / 255
            self._fresh = True
        return self.last

    def draw(self, canvas: np.ndarray, t: float) -> None:
        img = self.frame()
        s = shake(keyed(self.keys, t), self.hits, t)
        H, W = self.H, self.W
        if self.matte:
            m = person_mask_hd(img)
            if self._mask is not None:
                m = 0.7 * m + 0.3 * self._mask              # calm flicker without dragging a ghost edge
            self._mask = m
            alpha, img = refine_matte(img, m)
        if self.sharpen:                                    # unsharp mask: phone footage is often soft
            img = np.clip(img + self.sharpen * (img - cv2.GaussianBlur(img, (0, 0), 2.0)), 0, 1)

        def warp(src, sc, border=cv2.BORDER_REFLECT):
            M = cv2.getRotationMatrix2D((W * s["x"], H * s["y"]), s["roll"], sc)
            M[0, 2] += (0.5 - s["x"]) * W
            M[1, 2] += (0.5 - s["y"]) * H
            return cv2.warpAffine(src, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=border)
        identity = s["scale"] == 1 and not s["roll"] and s["x"] == 0.5 and s["y"] == 0.5
        if s["zoomblur"] > 0.001:      # radial zoom blur: average of progressively bigger copies
            n = 6
            out = sum(warp(img, s["scale"] * (1 + s["zoomblur"] * i / n)) for i in range(n)) / n
        else:
            out = img if identity else warp(img, s["scale"])
        if s["blur"] > 0.1:
            out = cv2.GaussianBlur(out, (0, 0), s["blur"])
        if self.vignette:
            out = out * self.vmask
        a = s["opacity"]
        if self.matte:
            m = alpha * self.edge
            if not identity:
                m = warp(m, s["scale"], cv2.BORDER_CONSTANT)
            m3 = m[..., None] * a
            if self.shadow:
                sh = cv2.GaussianBlur(m, (0, 0), W * 0.03)       # soft floor shadow, not a halo
                off = int(H * 0.02)
                sha = np.zeros_like(sh)
                sha[off:, off // 2:] = sh[:-off, : W - off // 2]
                _over(canvas, np.zeros(3, np.float32), (sha * self.shadow * a)[..., None])
            if self.outline:
                col, wfrac = self.outline
                k = max(1, int(wfrac * W))
                ring = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1)))
                _over(canvas, hex_rgb(col), (cv2.GaussianBlur(ring, (0, 0), 1.0) * a)[..., None])
            _over(canvas, out, m3)
            return
        if self.box:
            roi = canvas[self.by:self.by + H, self.bx:self.bx + W]
            _over(roi, out[: roi.shape[0], : roi.shape[1]], (self.boxmask * a)[: roi.shape[0], : roi.shape[1]])
            return
        canvas[:] = canvas * (1 - a) + out * a

    def close(self):
        self.p.kill()


def _flash(canvas: np.ndarray, L: dict, t: float) -> None:
    """White flash or a warm light leak sweeping across, peaking at each time in `at`."""
    H, W = canvas.shape[:2]
    dur = L.get("dur", 0.3)
    col = hex_rgb(L.get("color", "#FFFFFF" if L.get("style", "flash") == "flash" else "#FF8A3D"))
    for t0 in L.get("at", []):
        u = (t - t0) / dur
        if not -0.5 <= u <= 1:
            continue
        amt = (1 + u * 2) if u < 0 else (1 - u) ** 2          # quick rise, smooth fall
        amt *= L.get("strength", 0.85)
        if L.get("style", "flash") == "flash":
            canvas[:] = canvas * (1 - amt) + col * amt
        else:                                                   # leak: a soft glow travelling corner to corner
            yy, xx = np.mgrid[0:H:4, 0:W:4].astype(np.float32)
            p = np.clip(u + 0.5, 0, 1.5)
            cx, cy = W * (-0.2 + 1.2 * p), H * (0.1 + 0.6 * p)
            g = np.exp(-(((xx - cx) / (0.6 * W)) ** 2 + ((yy - cy) / (0.45 * H)) ** 2))
            g = cv2.resize(g, (W, H))[..., None] * amt
            canvas[:] = 1 - (1 - canvas) * (1 - col * g)        # screen blend


# ---------------------------------------------------------------- scene

def render_scene(scene_path: Path, out: Path, log=print) -> Path:
    scene_path = Path(scene_path)
    spec = json.loads(scene_path.read_text())
    base = scene_path.parent
    W, H = spec.get("size", [1080, 1920])
    fps = spec.get("fps", 30)
    dur = float(spec["dur"])
    shutter = spec.get("motion_blur", 24)   # max sub-frames per frame     # sub-frames per frame for moving phones
    layers = []
    for L in spec["layers"]:
        kind = L["type"]
        if kind == "video":
            layers.append(("video", VideoLayer(L, W, H, fps, dur, base), L))
        elif kind == "phone":
            screens = []
            for sp in L["screens"]:
                sp = {"file": sp[0], "at": sp[1]} if isinstance(sp, (list, tuple)) else dict(sp)
                sp["file"] = str(base / sp["file"])
                screens.append(sp)
            layers.append(("phone", Phone(int(L.get("width", 0.5) * W), screens, L.get("colour", "#16171B"), fps,
                                          L.get("aspect"), L.get("taps")), L))
        elif kind == "text":
            layers.append(("text", _text_layer(L, W, H), L))
        elif kind == "flash":
            layers.append(("flash", None, L))
        elif kind == "image":
            im = Image.open(base / L["file"]).convert("RGBA")
            w = int(L.get("width", 0.3) * W)
            im = im.resize((w, int(w * im.height / im.width)), Image.LANCZOS)
            layers.append(("image", np.asarray(im, np.float32) / 255, L))
        else:
            raise StudioError(f"Unknown layer type {kind!r}")
    cut_off = framing_issues(layers, W, H, dur)
    for c in cut_off:
        log(f"  WARNING {Path(scene_path).name}: {c['layer']} rests {c['px']} px ({c['share']:.0%}) past (or against) the "
            f"{c['edge']} edge at {c['t']} s. Keep it inside the frame, or mark it \"bleed\": true if intended.")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-vf", TO_BT709,
                            "-c:v", "libx264", "-preset", "medium",
                            "-crf", "14", "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709",
                            "-colorspace", "bt709", str(out)], stdin=subprocess.PIPE)
    n = int(round(dur * fps))
    grain = spec.get("grain", 0.012)
    rng = np.random.default_rng(3)
    for i in range(n):
        t = i / fps
        canvas = background(spec.get("bg", {}), W, H, t) if "bg" in spec else np.zeros((H, W, 3), np.float32)
        for kind, obj, L in layers:
            if not (L.get("from", 0) <= t < L.get("to", 1e9)):
                if kind == "video":
                    obj.frame()        # keep the decoder in step
                continue
            lt = t - L.get("from", 0)
            if kind == "video":
                obj.draw(canvas, lt)
            elif kind == "text":
                obj(canvas, lt)
            elif kind == "flash":
                _flash(canvas, L, lt)
            elif kind in ("phone", "image"):
                keys = L.get("keys", [])
                hits = L.get("shake", [])
                state = lambda tt: shake(keyed(keys, tt), hits, tt)
                s0, s1 = state(lt), state(lt + 0.5 / fps)
                moving = any(abs(s0[k] - s1[k]) > tol for k, tol in
                             (("x", 0.002), ("y", 0.002), ("yaw", 0.4), ("pitch", 0.4), ("roll", 0.4), ("scale", 0.004)))
                subs = 1
                if moving:
                    th, tw = (obj.bh, obj.bw) if kind == "phone" else obj.shape[:2]
                    p0, p1 = project(tw, th, s0, W, H), project(tw, th, s1, W, H)
                    disp = float(np.abs(p1 - p0).max())
                    subs = int(min(max(math.ceil(disp / 5), 2), shutter))
                if subs > 1:
                    acc = np.zeros_like(canvas)
                    for j in range(subs):
                        tmp = canvas.copy()
                        tj = lt + (j / subs) * 0.5 / fps
                        tex = obj.texture(tj) if kind == "phone" else obj
                        draw_plane(tmp, tex, state(tj), L.get("shadow", 0.28 if kind == "phone" else 0.18))
                        acc += tmp
                    canvas = acc / subs
                else:
                    tex = obj.texture(lt) if kind == "phone" else obj
                    draw_plane(canvas, tex, s0, L.get("shadow", 0.28 if kind == "phone" else 0.18))
        fade = spec.get("fade_out", 0)
        if fade and t > dur - fade:
            canvas *= max(0.0, (dur - t) / fade)
        if grain:
            canvas += rng.standard_normal((H // 2, W // 2, 1)).astype(np.float32).repeat(2, 0).repeat(2, 1) * grain
        enc.stdin.write((np.clip(canvas, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes())
    enc.stdin.close()
    enc.wait()
    for kind, obj, _ in layers:
        if kind == "video":
            obj.close()
    # Sidecar for `studio review`: what text this scene puts on screen, and when.
    meta = {"scene": str(scene_path), "dur": dur, "phones": sum(1 for L in spec["layers"] if L["type"] == "phone"),
            "windows": sum(1 for L in spec["layers"] if L["type"] == "image" and L.get("device") == "window"),
            "cut_off": cut_off,
            "text": [{"at": max(0.0, L.get("from", 0) + L.get("at", 0)), "lines": L["lines"],
                      "font_px_frac": round(L.get("size", 0.07) * 0.56, 4), "weight": L.get("weight", 800),
                      "box": bool(L.get("box"))} for L in spec["layers"] if L["type"] == "text"]}
    Path(str(out) + ".scene.json").write_text(json.dumps(meta, indent=1))
    log(f"scene {scene_path.name}: {n} frames -> {out}")
    return out
