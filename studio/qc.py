"""Quality control: contact sheets for eyeballing frames, and a technical report for delivery."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np

from .media import FONTS_DIR, StudioError, probe, run


def grab_frame(video: Path, t: float, width: int = 360) -> np.ndarray:
    from .media import to_sdr_filters
    vf = ",".join([f"scale={width}:-2", *to_sdr_filters(probe(video))])
    raw = run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
               "-vf", vf, "-f", "image2pipe", "-vcodec", "png", "-"]).stdout
    import cv2
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise StudioError(f"Could not grab a frame at {t:.2f}s")
    return img


def contact_sheet(video: str | Path, out: str | Path, times: list[float] | None = None, every: float | None = None,
                  count: int = 12, cols: int | None = None, width: int = 300) -> Path:
    """One image with labelled frames: the fastest way to review an edit."""
    from PIL import Image, ImageDraw, ImageFont
    video, out = Path(video), Path(out)
    info = probe(video)
    dur = info.duration
    if not times:
        if every:
            times = list(np.arange(every / 2, dur, every))
        else:
            times = [dur * (i + 0.5) / count for i in range(count)]
    times = [min(max(t, 0), max(dur - 0.05, 0)) for t in times]
    frames = [grab_frame(video, t, width) for t in times]
    h, w = frames[0].shape[:2]
    cols = cols or min(len(frames), 6 if h > w else 4)
    rows = (len(frames) + cols - 1) // cols
    pad, label_h = 8, 26
    sheet = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + label_h + pad) + pad), (24, 24, 28))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(str(FONTS_DIR / "Montserrat-Bold.ttf"), 16)
    except OSError:
        font = ImageFont.load_default()
    for i, (t, fr) in enumerate(zip(times, frames)):
        r, c = divmod(i, cols)
        x, y = pad + c * (w + pad), pad + r * (h + label_h + pad)
        sheet.paste(Image.fromarray(fr[:, :, ::-1]), (x, y + label_h))
        draw.text((x + 2, y + 4), f"{t:6.2f}s", fill=(255, 220, 0), font=font)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)
    return out


def report(video: str | Path, target_lufs: float = -14.0) -> dict:
    """Technical QC: format, loudness, peaks, black frames, silence, platform readiness."""
    video = Path(video)
    data = json.loads(run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format",
                           str(video)]).stdout)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), {})
    dur = float(data["format"]["duration"])
    r: dict = {
        "file": str(video), "duration": round(dur, 2), "size_mb": round(int(data["format"]["size"]) / 1e6, 2),
        "video": {"codec": v.get("codec_name"), "width": v.get("width"), "height": v.get("height"),
                  "fps": v.get("avg_frame_rate"), "pix_fmt": v.get("pix_fmt"),
                  "bitrate_mbps": round(int(data["format"].get("bit_rate", 0)) / 1e6, 2)},
        "audio": {"codec": a.get("codec_name"), "sample_rate": a.get("sample_rate"), "channels": a.get("channels")},
    }
    if a:
        err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-map", "0:a:0",
                              "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, stdin=subprocess.DEVNULL).stderr.decode()
        summary = err[err.rfind("Summary:"):]
        m_i = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary)
        m_lra = re.search(r"LRA:\s+([\d.]+) LU", summary)
        m_tp = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
        r["audio"].update({
            "integrated_lufs": float(m_i.group(1)) if m_i and m_i.group(1) != "-inf" else None,
            "loudness_range_lu": float(m_lra.group(1)) if m_lra else None,
            "true_peak_dbfs": float(m_tp.group(1)) if m_tp and m_tp.group(1) != "-inf" else None,
        })
        sil = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-map", "0:a:0", "-af",
                              "silencedetect=n=-50dB:d=1.5", "-f", "null", "-"], capture_output=True, stdin=subprocess.DEVNULL).stderr.decode()
        r["audio"]["silences_over_1_5s"] = len(re.findall(r"silence_start", sil))
    blk = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vf",
                          "blackdetect=d=0.25:pix_th=0.08", "-an", "-f", "null", "-"], capture_output=True, stdin=subprocess.DEVNULL).stderr.decode()
    r["video"]["black_segments"] = [
        {"start": float(s), "end": float(e)} for s, e in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", blk)]

    issues, notes = [], []
    W, H = r["video"]["width"] or 0, r["video"]["height"] or 0
    if v.get("codec_name") != "h264":
        issues.append("Video codec is not H.264: Instagram/Facebook prefer H.264.")
    if v.get("pix_fmt") != "yuv420p":
        issues.append("Pixel format is not yuv420p: may not play on phones.")
    if W and H and (W, H) not in ((1080, 1920), (1080, 1350), (1080, 1080), (1920, 1080)):
        issues.append(f"{W}x{H} is not a standard social size (1080x1920 / 1080x1350 / 1080x1080 / 1920x1080).")
    lufs = r["audio"].get("integrated_lufs")
    if a and lufs is not None and lufs <= -60:
        notes.append("Silent soundtrack: add music inside the Instagram/Facebook app when posting.")
    elif a and lufs is not None and abs(lufs - target_lufs) > 1.5:
        issues.append(f"Loudness {lufs} LUFS is off target ({target_lufs}).")
    tp = r["audio"].get("true_peak_dbfs")
    if tp is not None and tp > -0.5:
        issues.append(f"True peak {tp} dBFS is too hot: risk of clipping after platform encoding.")
    if not a:
        issues.append("No audio track: platforms may treat the video as silent.")
    for b in r["video"]["black_segments"]:
        if b["start"] > 0.05 and b["end"] < dur - 0.6:
            issues.append(f"Unexpected black frames {b['start']:.2f}-{b['end']:.2f}s.")
    if dur > 90 and H > W:
        issues.append("Over 90 s: Reels longer than 90 s may not be recommended to non-followers.")
    r["issues"] = issues
    r["notes"] = notes
    r["ok"] = not issues
    return r
