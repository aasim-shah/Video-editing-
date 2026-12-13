"""Render one timeline segment to an intermediate file at the final size and frame rate.

Pipeline per segment:  ffmpeg decode -> numpy frame -> camera move (affine warp) -> ffmpeg encode
The camera move covers framing (cover / contain / blurred fill / face-tracked reframe), punch-ins,
Ken Burns, pans, drift and handheld shake. Colour grading happens in the encoder.
"""
from __future__ import annotations

import math
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .faces import Track, detect_image, detect_track
from .grades import grade_filters
from .media import TO_BT709, StudioError, probe
from .plan import Plan, Segment


@dataclass
class RenderSettings:
    width: int
    height: int
    fps: int
    draft: bool = False

    @property
    def x264(self) -> list[str]:
        # Intermediates are near-lossless so the final encode is the only real compression step.
        return ["-c:v", "libx264", "-preset", "ultrafast" if self.draft else "veryfast",
                "-crf", "26" if self.draft else "12", "-pix_fmt", "yuv420p"]


def smoothstep(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def ease_in_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 0.5 - 0.5 * math.cos(math.pi * x)


def atempo_chain(speed: float) -> list[str]:
    """atempo only accepts 0.5..2.0 per instance, so chain them."""
    out, s = [], speed
    while s > 2.0:
        out.append("atempo=2.0"); s /= 2.0
    while s < 0.5:
        out.append("atempo=0.5"); s /= 0.5
    if abs(s - 1.0) > 1e-3:
        out.append(f"atempo={s:.5f}")
    return out


def _hex_bgr(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return int(c[4:6], 16), int(c[2:4], 16), int(c[0:2], 16)


class Camera:
    """Works out, for each output frame, how the source frame is scaled, positioned and rotated."""

    def __init__(self, seg: Segment, rs: RenderSettings, src_w: int, src_h: int, n: int, track: Track | None):
        self.seg, self.rs, self.sw, self.sh, self.n, self.track = seg, rs, src_w, src_h, n, track
        self.cover = max(rs.width / src_w, rs.height / src_h)
        self.contain = min(rs.width / src_w, rs.height / src_h)
        rng = np.random.default_rng(seg.index * 101 + 7)
        # smooth random walk for handheld shake
        k = max(int(rs.fps * 0.25), 1)
        noise = rng.standard_normal((n + 2 * k, 3))
        kernel = np.hanning(2 * k + 1); kernel /= kernel.sum()
        self.shake = np.stack([np.convolve(noise[:, j], kernel, mode="same")[k:k + n] for j in range(3)], axis=1)
        if n:
            self.shake /= (np.abs(self.shake).max(axis=0) + 1e-9)

    def base_center(self, i: int) -> tuple[float, float]:
        if self.seg.fit == "track" and self.track is not None and self.track.found:
            cx, cy, _ = self.track.at(i)
            return cx, cy
        if self.seg.focus:
            return float(self.seg.focus[0]), float(self.seg.focus[1])
        return 0.5, 0.5

    def punch(self, t: float, i: int) -> tuple[float, float, float, float]:
        """(zoom multiplier, weight, centre x, centre y) from the active punch-in, if any."""
        for p in self.seg.punches:
            if p.start <= t < p.end:
                w = 1.0 if p.ease <= 0 else ease_in_out((t - p.start) / p.ease)
                if isinstance(p.center, (list, tuple)):
                    px, py = float(p.center[0]), float(p.center[1])
                elif p.center == "face" and self.track is not None and self.track.found:
                    px, py, _ = self.track.at(i)
                else:
                    px, py = self.base_center(i)
                return 1 + (p.scale - 1) * w, w, px, py
        return 1.0, 0.0, 0.0, 0.0

    def matrix(self, i: int) -> np.ndarray:
        seg, W, H = self.seg, self.rs.width, self.rs.height
        T = max(seg.duration, 1e-6)
        t = i / self.rs.fps
        p = t / T
        a = seg.motion_amount
        fit_scale = self.contain if seg.fit in ("contain", "blur") else self.cover

        z = seg.zoom
        m = seg.motion
        if m == "kenburns-in":
            z *= 1 + 0.10 * a * ease_in_out(p)
        elif m == "kenburns-out":
            z *= 1 + 0.10 * a * (1 - ease_in_out(p))
        elif m.startswith("pan-"):
            z *= 1 + 0.12 * a
        elif m == "drift":
            z *= 1 + 0.05 * a
        elif m == "shake":
            z *= 1 + 0.035 * a

        if seg.roll:                    # cover the frame after rotating: no black corners
            r = math.radians(abs(seg.roll))
            z *= math.cos(r) + max(W, H) / min(W, H) * math.sin(r)
        pz, pw, px, py = self.punch(t, i)
        z *= pz
        cx, cy = self.base_center(i)
        if pw > 0:
            cx, cy = cx + (px - cx) * pw, cy + (py - cy) * pw

        s = fit_scale * z
        # room to move = how much of the source lies outside the visible window (normalised)
        room_x = max(0.0, 1 - W / (s * self.sw)) / 2
        room_y = max(0.0, 1 - H / (s * self.sh)) / 2
        if m.startswith("pan-"):
            q = (ease_in_out(p) * 2 - 1) * 0.9
            if m == "pan-left": cx = 0.5 + room_x * -q
            if m == "pan-right": cx = 0.5 + room_x * q
            if m == "pan-up": cy = 0.5 + room_y * -q
            if m == "pan-down": cy = 0.5 + room_y * q
        elif m == "drift":
            cx += room_x * 0.6 * math.sin(2 * math.pi * t / 7.0)
            cy += room_y * 0.6 * math.sin(2 * math.pi * t / 9.0 + 1.0)

        if seg.frame:                   # place the subject off-centre (rule of thirds, headroom)
            fx, fy = float(seg.frame[0]), float(seg.frame[1])
            cx -= (fx - 0.5) * W / (s * self.sw)
            cy -= (fy - 0.5) * H / (s * self.sh)

        angle = float(seg.roll)
        ox = oy = 0.0
        if m == "shake" and self.n:
            sx, sy, sr = self.shake[min(i, self.n - 1)]
            ox, oy = sx * 7 * a * W / 1080, sy * 7 * a * W / 1080
            angle += sr * 0.35 * a

        # Keep the frame filled when filling (cover/track): clamp the centre inside the source.
        if seg.fit in ("cover", "track") and (angle == 0.0 or seg.roll):
            cx = min(max(cx, 0.5 - room_x), 0.5 + room_x) if room_x > 0 else 0.5
            cy = min(max(cy, 0.5 - room_y), 0.5 + room_y) if room_y > 0 else 0.5

        src_px, src_py = cx * self.sw, cy * self.sh
        rad = math.radians(angle)
        c, si = math.cos(rad) * s, math.sin(rad) * s
        # x' = R*S*(x - src) + centre + shake offset
        return np.array([
            [c, -si, W / 2 + ox - (c * src_px - si * src_py)],
            [si, c, H / 2 + oy - (si * src_px + c * src_py)],
        ], dtype=np.float64)


def _frame_source(seg: Segment, rs: RenderSettings, max_zoom: float):
    """Yield (frame, src_w, src_h) for each output frame, decoded at a resolution that is just enough."""
    import cv2
    W, H = rs.width, rs.height
    if seg.kind == "image":
        from PIL import Image, ImageOps
        img = ImageOps.exif_transpose(Image.open(seg.path))
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (0, 0, 0, 255))
        img = Image.alpha_composite(bg, img).convert("RGB")
        arr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        h, w = arr.shape[:2]
        k = min(1.0, max(W / w, H / h) * max_zoom * 1.05)
        if k < 1.0:
            arr = cv2.resize(arr, (int(w * k) // 2 * 2, int(h * k) // 2 * 2), interpolation=cv2.INTER_AREA)
        if seg.flip:
            arr = cv2.flip(arr, 1)
        h, w = arr.shape[:2]
        n = max(int(round(seg.duration * rs.fps)), 1)

        def gen():
            for _ in range(n):
                yield arr
        return gen(), w, h, None

    info = probe(seg.path)
    sw, sh = info.display_size
    k = min(1.0, max(W / sw, H / sh) * max_zoom * 1.05)
    dw, dh = max(int(sw * k) // 2 * 2, 2), max(int(sh * k) // 2 * 2, 2)
    from .media import to_sdr_filters
    vf = [*to_sdr_filters(info), f"setpts=(PTS-STARTPTS)/{seg.speed:.6f}", f"fps={rs.fps}",
          f"scale={dw}:{dh}:flags=bicubic"]
    if seg.flip:
        vf.append("hflip")
    if seg.reverse:
        vf.append("reverse")
    errf = tempfile.TemporaryFile()
    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-ss", f"{seg.src_in:.4f}", "-t", f"{seg.src_out - seg.src_in:.4f}",
         "-i", str(seg.path), "-an", "-vf", ",".join(vf), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errf, bufsize=dw * dh * 3 * 4)
    size = dw * dh * 3

    def gen():
        try:
            while True:
                buf = proc.stdout.read(size)
                if len(buf) < size:
                    break
                yield np.frombuffer(buf, np.uint8).reshape(dh, dw, 3)
        finally:
            proc.stdout.close()
            proc.wait()
    return gen(), dw, dh, (proc, errf)


def render_segment(seg: Segment, plan: Plan, rs: RenderSettings, work: Path, log=print,
                   want_faces: bool = False) -> tuple[Path, np.ndarray | None]:
    """Render a segment. Returns (file, faces) where faces[i] = (x, y, height) of the main face in
    OUTPUT frame i, normalised 0..1 (NaN when no face) - used to keep titles off faces."""
    import cv2
    W, H, fps = rs.width, rs.height, rs.fps
    n = max(int(round(seg.duration * fps)), 1)
    dur = n / fps
    out = work / f"seg_{seg.index:03d}.mkv"

    max_zoom = seg.zoom * max([p.scale for p in seg.punches] + [1.0])
    if seg.roll:
        r = math.radians(abs(seg.roll))
        max_zoom *= math.cos(r) + max(rs.width, rs.height) / min(rs.width, rs.height) * math.sin(r)
    max_zoom *= {"kenburns-in": 1.1, "kenburns-out": 1.1, "drift": 1.05, "shake": 1.04}.get(seg.motion, 1.0)
    if seg.motion.startswith("pan-"):
        max_zoom *= 1.12

    track = None
    needs_face = seg.fit == "track" or any(p.center == "face" for p in seg.punches)
    if needs_face or want_faces:
        if seg.kind == "image":
            track = detect_image(seg.path, n)
        else:
            track = detect_track(seg.path, seg.src_in, seg.src_out, n, work / "cache")
            if seg.reverse:
                track = Track(track.cx[::-1], track.cy[::-1], track.size[::-1], track.found)
        if seg.flip and track is not None:
            track = Track(1 - track.cx, track.cy, track.size, track.found)
        if not track.found and needs_face:
            log(f"  segment {seg.index}: no face found, framing centre instead")

    frames, sw, sh, dec = _frame_source(seg, rs, max_zoom)
    cam = Camera(seg, rs, sw, sh, n, track)
    faces = np.full((n, 3), np.nan) if track is not None and track.found else None
    bg_bgr = _hex_bgr(plan.background)

    # ---- encoder ---------------------------------------------------------------------------
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
    if not seg.mute and seg.kind == "video":
        cmd += ["-ss", f"{seg.src_in:.4f}", "-t", f"{seg.src_out - seg.src_in:.4f}", "-i", str(seg.path)]
        af = []
        if seg.reverse:
            af.append("areverse")
        af += atempo_chain(seg.speed)
        if seg.volume != 1.0:
            af.append(f"volume={seg.volume:.3f}")
        # tiny fades kill clicks at every cut
        af.append("afade=t=in:d=0.012")
        if seg.audio_fade_in:
            af.append(f"afade=t=in:d={seg.audio_fade_in:.3f}")
        af += ["aresample=48000", "aformat=sample_fmts=s16:channel_layouts=stereo", "apad"]
        fo = max(seg.audio_fade_out, 0.012)
        af.append(f"afade=t=out:st={max(dur - fo, 0):.4f}:d={fo:.4f}")
        cmd += ["-map", "0:v", "-map", "1:a:0", "-af", ",".join(af)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a"]
    grade = seg.grade or plan.grade
    vf = grade_filters(grade, plan.base_dir) + [TO_BT709, "format=yuv420p"]
    cmd += ["-vf", ",".join(vf), *rs.x264, "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
            "-t", f"{dur:.4f}", str(out)]
    errf = tempfile.TemporaryFile()
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errf)

    blank = np.empty((H, W, 3), np.uint8)
    blank[:] = bg_bgr
    last = None
    written = 0
    try:
        for i, frame in enumerate(frames):
            if i >= n:
                break
            M = cam.matrix(i)
            if faces is not None:
                fx, fy, fh = track.at(i)
                faces[i] = ((M[0, 0] * fx * sw + M[0, 1] * fy * sh + M[0, 2]) / W,
                            (M[1, 0] * fx * sw + M[1, 1] * fy * sh + M[1, 2]) / H,
                            fh * sh * math.hypot(M[0, 0], M[1, 0]) / H)
            last = _compose(frame, M, seg.fit, W, H, bg_bgr, blank)
            enc.stdin.write(last.tobytes())
            written += 1
        # pad if the decoder delivered slightly fewer frames than the timeline needs
        while written < n:
            if last is None:
                raise StudioError(f"timeline[{seg.index}]: could not decode any frames from {seg.path.name}")
            enc.stdin.write(last.tobytes())
            written += 1
        enc.stdin.close()
    except BrokenPipeError:
        pass
    enc.wait()
    if dec is not None:
        frames.close()
        proc, derr = dec
        if proc.returncode not in (0, None, -15) and written == 0:
            derr.seek(0)
            raise StudioError(f"Decoding {seg.path.name} failed:\n{derr.read().decode(errors='replace')[-800:]}")
    if enc.returncode != 0:
        errf.seek(0)
        raise StudioError(f"Encoding segment {seg.index} failed:\n{errf.read().decode(errors='replace')[-1200:]}")
    return out, faces


def _compose(frame: np.ndarray, M: np.ndarray, fit: str, W: int, H: int, bg_bgr, blank: np.ndarray) -> np.ndarray:
    import cv2
    if fit == "blur":
        # Blurred, darkened, cover-scaled copy of the frame behind the shot: the pro way to put
        # landscape footage in a vertical video without black bars.
        h, w = frame.shape[:2]
        small_w, small_h = max(W // 10, 8), max(H // 10, 8)
        sc = max(small_w / w, small_h / h)
        tmp = cv2.resize(frame, (max(int(w * sc), 1), max(int(h * sc), 1)), interpolation=cv2.INTER_AREA)
        y0 = max((tmp.shape[0] - small_h) // 2, 0); x0 = max((tmp.shape[1] - small_w) // 2, 0)
        tmp = tmp[y0:y0 + small_h, x0:x0 + small_w]
        tmp = cv2.GaussianBlur(tmp, (0, 0), 3)
        bg = cv2.resize(tmp, (W, H), interpolation=cv2.INTER_LINEAR)
        bg = cv2.convertScaleAbs(bg, alpha=0.55, beta=0)
        return cv2.warpAffine(frame, M, (W, H), dst=bg, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_TRANSPARENT)
    if fit == "contain":
        out = blank.copy()
        return cv2.warpAffine(frame, M, (W, H), dst=out, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_TRANSPARENT)
    return cv2.warpAffine(frame, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
