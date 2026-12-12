"""Break down a reference reel (a pro edit the owner likes) into numbers we can match.

    studio ref raw/reference.mp4

Writes <name>.ref.json and <name>.ref.jpg (a frame every 0.5 s) next to the file. Look at the sheet: the numbers
say how fast and how loud, the frames say how it's designed (framing, type, backgrounds, graphics).
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from .media import probe
from .qc import contact_sheet, report as qc_report
from .review import _audio, _frames, _onset_env, detect_cuts


def palette(frames: np.ndarray, path: Path, k: int = 5) -> list[str]:
    from .media import run
    raw = run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vf", "fps=2,scale=48:84", "-f", "rawvideo",
               "-pix_fmt", "rgb24", "-"]).stdout
    px = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.float32)
    if len(px) < k:
        return []
    _, labels, centres = cv2.kmeans(px, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0), 3,
                                    cv2.KMEANS_PP_CENTERS)
    order = np.argsort(-np.bincount(labels.ravel(), minlength=k))
    return ["#%02X%02X%02X" % tuple(int(v) for v in centres[i]) for i in order]


def analyse(video: str | Path) -> dict:
    video = Path(video)
    info = probe(video)
    fps = 10.0
    fr = _frames(video, fps)
    cuts, diff = detect_cuts(fr, fps)
    dur = info.duration
    shots = np.diff([0.0] + cuts + [dur])
    blurred = np.stack([cv2.GaussianBlur(f, (0, 0), 2.5) for f in fr])
    bd = np.abs(np.diff(blurred, axis=0)).mean((1, 2))
    big = [i / fps for i, v in enumerate(bd) if v > 20]
    out = {"file": str(video), "duration": round(dur, 2), "size": f"{info.width}x{info.height}",
           "cuts": [round(c, 2) for c in cuts], "cuts_per_second": round(len(cuts) / max(dur, 0.1), 2),
           "average_shot": round(float(shots.mean()), 2), "longest_shot": round(float(shots.max()), 2),
           "motion_median": round(float(np.median(diff)), 1), "big_moves_per_second": round(len(big) / max(dur, .1), 2),
           "brightness_mean": round(float(fr.mean()), 1),
           "white_background_share": round(float(np.mean(fr[:, :20].mean((1, 2)) > 215)), 2),
           "palette": palette(fr, video)}
    if info.has_audio:
        x = _audio(video)
        env, hop = _onset_env(x)
        thr = np.median(env) * 3 + 1e-6
        peaks = [i for i in range(1, len(env) - 1) if env[i] > thr and env[i] >= env[i - 1] and env[i] >= env[i + 1]]
        hits, last = [], -1.0
        for i in peaks:
            if i * hop - last > 0.12:
                hits.append(round(i * hop, 2)); last = i * hop
        out["audio_hits_per_second"] = round(len(hits) / max(dur, .1), 2)
        out["cuts_with_a_hit"] = round(np.mean([any(abs(h - c) < 0.12 for h in hits) for c in cuts]), 2) if cuts else None
        a = qc_report(video).get("audio") or {}
        out["loudness_lufs"] = a.get("integrated_lufs")
    sheet = video.with_suffix(".ref.jpg")
    contact_sheet(video, sheet, every=0.5)
    out["sheet"] = str(sheet)
    video.with_suffix(".ref.json").write_text(json.dumps(out, indent=1))
    return out
