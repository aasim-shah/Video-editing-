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

from .media import FONTS_DIR, StudioError, probe, to_sdr_filters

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
    """Interpolate keyframes at time t (seconds, scene-relative)."""
    out = dict(DEFAULTS)
    if not keys:
        return out
    keys = sorted(keys, key=lambda k: k["t"])
    props = {p for k in keys for p in k if p not in ("t", "ease")}
    for p in props:
        ks = [k for k in keys if p in k]
        if t <= ks[0]["t"]:
            out[p] = ks[0][p]
            continue
        out[p] = ks[-1][p]
        for a, b in zip(ks, ks[1:]):
            if a["t"] <= t <= b["t"]:
                u = (t - a["t"]) / max(b["t"] - a["t"], 1e-6)
                e = EASE[b.get("ease", "inout")](u)
                out[p] = a[p] + (b[p] - a[p]) * e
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

class Phone:
    """An iPhone-like device: rounded black body, thin rim, dynamic island, glass sheen."""

    def __init__(self, width_px: int, screens: list, colour: str = "#16171B"):
        self.sw = int(width_px)
        first = Image.open(screens[0][0])
        self.sh = int(self.sw * first.height / first.width)
        self.bez = max(6, int(self.sw * 0.035))
        self.bw, self.bh = self.sw + 2 * self.bez, self.sh + 2 * self.bez
        self.screens = [(self._screen(p), float(at)) for p, at in screens]
        self.body = self._body(colour)
        self._cache: dict = {}

    def _screen(self, path) -> np.ndarray:
        im = Image.open(path).convert("RGBA").resize((self.sw, self.sh), Image.LANCZOS)
        return np.asarray(im, np.float32) / 255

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

    def texture(self, t: float, swap: float = 0.32) -> np.ndarray:
        """RGBA texture of the whole device at time t (screen slides to the next one on its time)."""
        idx = max(i for i, (_, at) in enumerate(self.screens) if at <= t or i == 0)
        p = 1.0
        if idx > 0:
            p = min(1.0, (t - self.screens[idx][1]) / swap)
        key = (idx, round(p, 3))
        if key in self._cache:
            return self._cache[key]
        scr = self.screens[idx][0]
        if p < 1.0:
            e = EASE["expo"](p)
            prev = self.screens[idx - 1][0]
            off = int(e * self.sw)
            scr = np.zeros_like(prev)
            scr[:, : self.sw - off] = prev[:, off:]
            scr[:, self.sw - off:] = self.screens[idx][0][:, : off]
        tex = self.body.copy()
        b = self.bez
        # round the screen corners
        if not hasattr(self, "_mask"):
            k = 3
            m = Image.new("L", (self.sw * k, self.sh * k), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, self.sw * k - 1, self.sh * k - 1],
                                                radius=int(self.sw * 0.12 * k), fill=255)
            self._mask = np.asarray(m.resize((self.sw, self.sh), Image.LANCZOS), np.float32)[..., None] / 255
            # dynamic island + glass sheen, drawn once
            isl = Image.new("RGBA", (self.sw, self.sh), (0, 0, 0, 0))
            di = ImageDraw.Draw(isl)
            iw, ih = int(self.sw * 0.3), int(self.sw * 0.085)
            di.rounded_rectangle([(self.sw - iw) // 2, int(self.sw * 0.03), (self.sw + iw) // 2,
                                  int(self.sw * 0.03) + ih], radius=ih // 2, fill=(5, 5, 7, 255))
            self._island = np.asarray(isl, np.float32) / 255
            yy, xx = np.mgrid[0:self.sh, 0:self.sw].astype(np.float32)
            diag = (xx / self.sw + yy / self.sh * 0.6)
            self._sheen = (np.clip(1 - np.abs(diag - 0.55) / 0.25, 0, 1) ** 2 * 0.07)[..., None]
        a = scr[..., 3:4] * self._mask
        region = tex[b:b + self.sh, b:b + self.sw]
        region[..., :3] = region[..., :3] * (1 - a) + scr[..., :3] * a
        region[..., :3] += self._sheen * self._mask
        ia = self._island[..., 3:4]
        region[..., :3] = region[..., :3] * (1 - ia) + self._island[..., :3] * ia
        np.clip(tex, 0, 1, out=tex)
        if len(self._cache) > 64:
            self._cache.clear()
        self._cache[key] = tex
        return tex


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
        for im in imgs:
            words.append((im, x, y, order))
            x += im.shape[1] + gap_px
            order += 1
        y += lh + 2 * pad - (pad if box else 2 * pad)
    at, out = spec.get("at", 0.0), spec.get("out", 1e9)
    stagger, dur = spec.get("stagger", 0.07), spec.get("dur", 0.5)
    anim = spec.get("anim", "rise")

    def draw(canvas: np.ndarray, t: float) -> None:
        if t < at or t > out + 0.4:
            return
        for im, x, y, k in words:
            u = (t - at - k * stagger) / dur
            if u <= 0:
                continue
            e = EASE["expo"](min(u, 1))
            ex = 0.0 if t <= out else EASE["inout"](min((t - out) / 0.3, 1))
            h, w = im.shape[:2]
            alpha = 1.0
            if anim == "rise":          # slides up from behind an invisible line, like a mask reveal
                dy = int(round((1 - e) * h * 1.02 - ex * h * 1.02))
                src = im
                top = y + dy
                clip0, clip1 = y, y + h
                a0, a1 = max(top, clip0, 0), min(top + h, clip1, canvas.shape[0])
                if a1 <= a0:
                    continue
                src = im[a0 - top:a1 - top]
                yy = a0
            elif anim == "pop":
                sc = max(0.01, EASE["back"](min(u * 1.2, 1)) * (1 - ex))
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

class VideoLayer:
    def __init__(self, spec: dict, W: int, H: int, fps: float, dur: float, base: Path):
        path = (base / spec["file"]).resolve()
        info = probe(path)
        vf = to_sdr_filters(info) + [f"fps={fps}", f"scale={W}:{H}:force_original_aspect_ratio=increase",
                                       f"crop={W}:{H}", "format=rgb24"]
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", str(spec.get("in", 0)), "-i", str(path),
               "-t", str(dur + 1), "-vf", ",".join(vf), "-f", "rawvideo", "-"]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        self.W, self.H = W, H
        self.last = np.zeros((H, W, 3), np.float32)
        self.keys = spec.get("keys", [])

    def frame(self) -> np.ndarray:
        raw = self.p.stdout.read(self.W * self.H * 3)
        if len(raw) == self.W * self.H * 3:
            self.last = np.frombuffer(raw, np.uint8).reshape(self.H, self.W, 3).astype(np.float32) / 255
        return self.last

    def draw(self, canvas: np.ndarray, t: float) -> None:
        img = self.frame()
        s = keyed(self.keys, t)
        H, W = self.H, self.W
        def scaled(sc):
            M = cv2.getRotationMatrix2D((W * s["x"], H * s["y"]), s["roll"], sc)
            M[0, 2] += (0.5 - s["x"]) * W
            M[1, 2] += (0.5 - s["y"]) * H
            return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        if s["zoomblur"] > 0.001:      # radial zoom blur: average of progressively bigger copies
            n = 6
            out = sum(scaled(s["scale"] * (1 + s["zoomblur"] * i / n)) for i in range(n)) / n
        else:
            out = scaled(s["scale"]) if (s["scale"] != 1 or s["roll"]) else img
        if s["blur"] > 0.1:
            out = cv2.GaussianBlur(out, (0, 0), s["blur"])
        a = s["opacity"]
        canvas[:] = canvas * (1 - a) + out * a

    def close(self):
        self.p.kill()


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
            screens = [[str(base / p), at] for p, at in L["screens"]]
            layers.append(("phone", Phone(int(L.get("width", 0.5) * W), screens, L.get("colour", "#16171B")), L))
        elif kind == "text":
            layers.append(("text", _text_layer(L, W, H), L))
        elif kind == "image":
            im = Image.open(base / L["file"]).convert("RGBA")
            w = int(L.get("width", 0.3) * W)
            im = im.resize((w, int(w * im.height / im.width)), Image.LANCZOS)
            layers.append(("image", np.asarray(im, np.float32) / 255, L))
        else:
            raise StudioError(f"Unknown layer type {kind!r}")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium",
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
            elif kind in ("phone", "image"):
                keys = L.get("keys", [])
                s0, s1 = keyed(keys, lt), keyed(keys, lt + 0.5 / fps)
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
                        draw_plane(tmp, tex, keyed(keys, tj), L.get("shadow", 0.28 if kind == "phone" else 0.18))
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
    log(f"scene {scene_path.name}: {n} frames -> {out}")
    return out
