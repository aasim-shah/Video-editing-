"""Footage analysis: what an editor does before cutting.

- autocut: remove silences, dead air and filler words from talking-head footage (jump-cut style)
- scenes: find shot changes in existing footage
- beats: find the tempo and beat grid of a music track so cuts land on the beat
"""
from __future__ import annotations

import re
import subprocess

import numpy as np

from .media import StudioError, probe, run
from .titles import FILLERS


def silences(path, noise_db: float = -35.0, min_dur: float = 0.35) -> list[tuple[float, float]]:
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af",
                          f"silencedetect=n={noise_db}dB:d={min_dur}", "-f", "null", "-"],
                         capture_output=True, stdin=subprocess.DEVNULL).stderr.decode()
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    dur = probe(path).duration
    if len(ends) < len(starts):
        ends.append(dur)
    return [(max(s, 0.0), e) for s, e in zip(starts, ends)]


def _merge(ranges: list[list[float]], gap: float) -> list[list[float]]:
    out: list[list[float]] = []
    for s, e in sorted(ranges):
        if out and s - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def autocut(path, words: list[dict] | None = None, max_pause: float = 0.35, pad_before: float = 0.06,
            pad_after: float = 0.14, remove_fillers: bool = True, noise_db: float = -35.0,
            min_keep: float = 0.25) -> dict:
    """Ranges of `path` to KEEP so the talk flows with no dead air.

    With a transcript, keeps speech words (dropping fillers) and closes gaps longer than max_pause.
    Without one, falls back to silence detection on the audio.
    """
    info = probe(path)
    dur = info.duration
    if not info.has_audio:
        raise StudioError(f"{path} has no audio to cut on")
    removed_fillers = []
    if words:
        speech = []
        for w in words:
            key = re.sub(r"[^\w]", "", w["w"].lower())
            if remove_fillers and key in FILLERS:
                removed_fillers.append(w)
                continue
            speech.append([w["s"], w["e"]])
        keep = _merge(speech, max_pause)
    else:
        sil = silences(path, noise_db, max_pause)
        keep, t = [], 0.0
        for s, e in sil:
            if s > t:
                keep.append([t, s])
            t = e
        if t < dur:
            keep.append([t, dur])
    padded = []
    for i, (s, e) in enumerate(keep):
        s = max(0.0, s - pad_before)
        e = min(dur, e + pad_after)
        if padded and s < padded[-1][1]:
            # don't overlap the previous range: split the difference
            mid = (padded[-1][1] + s) / 2
            padded[-1][1] = mid
            s = mid
        if e - s >= min_keep:
            padded.append([round(s, 3), round(e, 3)])
    kept = sum(e - s for s, e in padded)
    return {
        "source_duration": round(dur, 2),
        "kept_duration": round(kept, 2),
        "removed_seconds": round(dur - kept, 2),
        "cuts": max(len(padded) - 1, 0),
        "fillers_removed": [f"{w['w']}@{w['s']:.2f}" for w in removed_fillers],
        "keep": [{"in": s, "out": e} for s, e in padded],
    }


def scenes(path, threshold: float = 0.3) -> list[float]:
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-an", "-vf",
                          f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
                         capture_output=True, stdin=subprocess.DEVNULL).stderr.decode()
    return [round(float(x), 3) for x in re.findall(r"pts_time:([\d.]+)", err)]


def beats(path, min_bpm: float = 70, max_bpm: float = 180) -> dict:
    """Tempo and beat times from spectral-flux onsets + autocorrelation + grid phase search."""
    sr, hop, n_fft = 22050, 256, 1024
    pcm = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(sr),
               "-f", "f32le", "-"]).stdout
    x = np.frombuffer(pcm, np.float32)
    if len(x) < sr * 2:
        raise StudioError("Need at least 2 seconds of audio to find the beat")
    n_frames = 1 + (len(x) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n_frames)[:, None]
    frames = x[idx] * np.hanning(n_fft)[None, :]
    mag = np.log1p(np.abs(np.fft.rfft(frames, axis=1)) * 10)
    flux = np.maximum(np.diff(mag, axis=0), 0).sum(axis=1)
    flux = np.concatenate([[0], flux])
    # normalise & remove slow trend
    k = 32
    trend = np.convolve(flux, np.ones(k) / k, mode="same")
    onset = np.maximum(flux - trend, 0)
    onset /= onset.max() + 1e-9
    fps = sr / hop
    # tempo via autocorrelation within the BPM range
    ac = np.correlate(onset, onset, mode="full")[len(onset) - 1:]
    lags = np.arange(len(ac))
    lo, hi = int(fps * 60 / max_bpm), int(fps * 60 / min_bpm)
    window = ac[lo:hi + 1]
    # mild preference for ~110-125 BPM, where most pop/edit music sits
    bpm_axis = 60 * fps / np.maximum(lags[lo:hi + 1], 1)
    weight = np.exp(-0.5 * (np.log2(bpm_axis / 118)) ** 2 / 0.9 ** 2)
    i = int(np.argmax(window * weight))
    # parabolic interpolation for a sub-frame period
    if 0 < i < len(window) - 1:
        a_, b_, c_ = window[i - 1], window[i], window[i + 1]
        denom = a_ - 2 * b_ + c_
        frac = 0.5 * (a_ - c_) / denom if denom else 0.0
    else:
        frac = 0.0
    period = lo + i + frac
    bpm = 60 * fps / period

    # Dynamic-programming beat tracker (Ellis 2007): each beat rewards strong onsets and
    # penalises deviation from the tempo, so the grid follows the music instead of drifting.
    env = onset / (onset.std() + 1e-9)
    n = len(env)
    score = env.copy()
    back = np.full(n, -1)
    tight = 100.0
    lo_p, hi_p = int(round(period * 0.5)), int(round(period * 2))
    for t in range(n):
        a = max(t - hi_p, 0)
        z = t - lo_p
        if z <= a:
            continue
        prev = np.arange(a, z)
        cost = -tight * np.log((t - prev) / period) ** 2
        cand = score[prev] + cost
        j = int(np.argmax(cand))
        score[t] = env[t] + cand[j]
        back[t] = prev[j]
    # start from the best-scoring frame in the last period and walk back
    tail = max(n - int(period) - 1, 0)
    t = tail + int(np.argmax(score[tail:]))
    beat_frames = []
    while t >= 0:
        beat_frames.append(t)
        t = back[t]
    beat_frames = np.array(beat_frames[::-1])
    times = [(f * hop + n_fft / 2) / sr for f in beat_frames]  # frame centre
    # downbeats: the beat phase (of 4) with the most onset energy
    strength = [onset[beat_frames[i::4]].sum() if len(beat_frames[i::4]) else 0 for i in range(4)]
    db0 = int(np.argmax(strength))
    return {
        "bpm": round(float(bpm), 1),
        "beat_interval": round(60 / bpm, 4),
        "beats": [round(float(t), 3) for t in times],
        "downbeats": [round(float(t), 3) for t in times[db0::4]],
    }
