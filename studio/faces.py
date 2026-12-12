"""Face tracking and a smooth "virtual camera operator".

detect_track() samples frames, finds the main face with OpenCV's YuNet detector (falls back to a
Haar cascade), fills gaps, and smooths the path so reframes and punch-ins move like a real
operator: steady while the subject is still, gliding when they move. Never jittery.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .media import MODELS_DIR, StudioError, probe, to_sdr_filters

YUNET = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
DETECT_WIDTH = 480  # analysis resolution; plenty for faces that fill a phone frame


@dataclass
class Track:
    """Face centre and size per output frame, normalised 0..1 to the source frame."""
    cx: np.ndarray
    cy: np.ndarray
    size: np.ndarray       # face height as a fraction of frame height
    found: bool            # was any face seen at all?

    def at(self, i: int) -> tuple[float, float, float]:
        i = min(max(i, 0), len(self.cx) - 1)
        return float(self.cx[i]), float(self.cy[i]), float(self.size[i])


class _Detector:
    def __init__(self, w: int, h: int):
        import cv2
        try:
            cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        except AttributeError:
            pass
        self.cv2 = cv2
        self.kind = "haar"
        if YUNET.exists() and hasattr(cv2, "FaceDetectorYN"):
            try:
                self.net = cv2.FaceDetectorYN.create(str(YUNET), "", (w, h), 0.6, 0.3, 50)
                self.kind = "yunet"
            except cv2.error:
                pass
        if self.kind == "haar":
            self.net = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

    def biggest(self, frame: np.ndarray) -> tuple[float, float, float, float] | None:
        """(x, y, w, h) of the most prominent face in pixels, or None."""
        if self.kind == "yunet":
            _, faces = self.net.detect(frame)
            if faces is None or len(faces) == 0:
                return None
            # prominence = area x confidence
            best = max(faces, key=lambda f: f[2] * f[3] * f[14])
            return float(best[0]), float(best[1]), float(best[2]), float(best[3])
        gray = self.cv2.cvtColor(frame, self.cv2.COLOR_BGR2GRAY)
        faces = self.net.detectMultiScale(gray, 1.1, 5, minSize=(30, 30))
        if len(faces) == 0:
            return None
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        return float(x), float(y), float(w), float(h)


def _decode_small(path: Path, start: float, dur: float, fps: float, width: int) -> tuple[list[np.ndarray], int, int]:
    info = probe(path)
    sw, sh = info.display_size
    w = min(width, sw) // 2 * 2
    h = int(round(sh * w / sw)) // 2 * 2
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(path),
           "-vf", ",".join([f"fps={fps}", f"scale={w}:{h}", *to_sdr_filters(info)]),
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    raw = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL).stdout
    n = len(raw) // (w * h * 3)
    frames = [np.frombuffer(raw, np.uint8, w * h * 3, i * w * h * 3).reshape(h, w, 3) for i in range(n)]
    return frames, w, h


def _smooth(x: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0 or len(x) < 3:
        return x
    r = int(3 * sigma)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    padded = np.pad(x, r, mode="edge")
    return np.convolve(padded, k, mode="valid")


def _median(x: np.ndarray, k: int) -> np.ndarray:
    if len(x) < k:
        return x
    r = k // 2
    padded = np.pad(x, r, mode="edge")
    return np.array([np.median(padded[i:i + k]) for i in range(len(x))])


def camera_path(target: np.ndarray, deadzone: float, follow: float) -> np.ndarray:
    """Lazy-follow camera: hold still until the target leaves the dead zone, then glide after it."""
    cam = np.empty_like(target)
    c = target[0]
    for i, t in enumerate(target):
        d = t - c
        if abs(d) > deadzone:
            c += (d - np.sign(d) * deadzone) * follow
        cam[i] = c
    return cam


def detect_image(path: Path, n_frames: int) -> Track:
    """Face position in a still image, repeated for n_frames."""
    from PIL import Image, ImageOps
    import cv2
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    arr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
    h, w = arr.shape[:2]
    k = min(1.0, 960 / max(w, h))
    if k < 1.0:
        arr = cv2.resize(arr, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
        h, w = arr.shape[:2]
    b = _Detector(w, h).biggest(arr)
    n = max(n_frames, 1)
    if b is None:
        return Track(np.full(n, 0.5), np.full(n, 0.42), np.zeros(n), False)
    x, y, bw, bh = b
    return Track(np.full(n, (x + bw / 2) / w), np.full(n, (y + bh * 0.45) / h), np.full(n, bh / h), True)


def detect_track(path: Path, src_in: float, src_out: float, n_frames: int, cache_dir: Path | None = None,
                 sample_fps: float = 10.0) -> Track:
    """Track the main face over [src_in, src_out] and resample it to n_frames output frames."""
    key = None
    if cache_dir is not None:
        st = path.stat()
        key = hashlib.sha1(f"{path.resolve()}|{st.st_mtime}|{src_in:.3f}|{src_out:.3f}|{n_frames}|v2".encode()).hexdigest()[:16]
        cf = cache_dir / f"track_{key}.json"
        if cf.exists():
            d = json.loads(cf.read_text())
            return Track(np.array(d["cx"]), np.array(d["cy"]), np.array(d["size"]), d["found"])

    dur = max(src_out - src_in, 0.05)
    frames, w, h = _decode_small(path, src_in, dur, sample_fps, DETECT_WIDTH)
    if not frames:
        raise StudioError(f"Could not read frames from {path.name} for face tracking")
    det = _Detector(w, h)
    xs, ys, ss = [], [], []
    for f in frames:
        b = det.biggest(f)
        if b is None:
            xs.append(np.nan); ys.append(np.nan); ss.append(np.nan)
        else:
            x, y, bw, bh = b
            xs.append((x + bw / 2) / w)
            # aim a little above the face centre: eyes sit on the upper third in good framing
            ys.append((y + bh * 0.45) / h)
            ss.append(bh / h)
    xs, ys, ss = map(np.array, (xs, ys, ss))
    found = bool(np.isfinite(xs).any())
    if not found:
        xs, ys, ss = np.full(len(xs), 0.5), np.full(len(xs), 0.42), np.full(len(xs), 0.0)
    else:
        idx = np.arange(len(xs))
        ok = np.isfinite(xs)
        xs = np.interp(idx, idx[ok], xs[ok])
        ys = np.interp(idx, idx[ok], ys[ok])
        ss = np.interp(idx, idx[ok], ss[ok])
        # kill single-frame false positives, then behave like a calm camera operator
        xs, ys, ss = _median(xs, 5), _median(ys, 5), _median(ss, 7)
        xs = _smooth(camera_path(xs, 0.04, 0.25), sample_fps * 0.35)
        ys = _smooth(camera_path(ys, 0.04, 0.25), sample_fps * 0.35)
        ss = _smooth(ss, sample_fps * 0.5)

    # resample to output frames
    t_src = np.linspace(0, 1, len(xs))
    t_out = np.linspace(0, 1, max(n_frames, 1))
    track = Track(np.interp(t_out, t_src, xs), np.interp(t_out, t_src, ys), np.interp(t_out, t_src, ss), found)
    if key is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"track_{key}.json").write_text(json.dumps({
            "cx": track.cx.round(5).tolist(), "cy": track.cy.round(5).tolist(),
            "size": track.size.round(5).tolist(), "found": found}))
    return track
