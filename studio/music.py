"""Original background music, synthesised from scratch: no samples, no licences, no Content ID claims.

A small arranger that writes a chord progression, bass and drums at a chosen tempo, with an
optional "drop": before it the track is soft and filtered (a thinking / intro feel), at the drop
the filter opens and the drums come in. Because we write the music, cut points can land exactly
on the beat: `studio music` prints the beat and bar times.

    studio music projects/x/music.wav --dur 10 --mood lofi --bpm 96 --drop 4.375

Moods:
    lofi     warm electric piano, dusty swung drums, vinyl hiss. Personal, chill, "working late".
    dreamy   slow pads and soft bells, no drums. Reflective, travel, golden hour.
    upbeat   bright plucks, four-on-the-floor kick, claps. Launches, reveals, energy.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .sfx import SR, _lowpass, _norm, write_wav


@dataclass
class Mood:
    bpm: float
    chords: list[list[int]]   # MIDI notes, one chord per bar
    keys: str                 # "epiano" | "pad" | "pluck"
    drums: str | None         # "lofi" | "four" | None
    swing: float = 0.0        # 0..0.33 of an 8th
    vinyl: bool = False
    brightness: float = 9000.0
    keys_octave: int = 0      # shift the keys part (phones barely play below ~200 Hz)


MOODS: dict[str, Mood] = {
    # ii9 - V13 - Imaj9 - vi9 in C, the classic lofi loop
    "lofi": Mood(84, [[50, 53, 57, 60, 64], [43, 53, 57, 59, 64], [48, 52, 55, 59, 62], [45, 55, 59, 60, 64]],
                 "epiano", "lofi", swing=0.18, vinyl=True, brightness=6500, keys_octave=1),
    # Imaj7 - IVmaj7 - vi7 - IVmaj9 in D, open voicings
    "dreamy": Mood(72, [[50, 57, 61, 64, 66], [55, 59, 62, 66, 69], [47, 54, 57, 62, 64], [55, 59, 62, 66, 69]],
                   "pad", None, brightness=7000),
    # vi - IV - I - V in C, pop
    "upbeat": Mood(112, [[57, 60, 64, 69], [53, 57, 60, 65], [48, 55, 60, 64], [55, 59, 62, 67]],
                   "pluck", "four", brightness=12000),
}


def _hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _add(buf: np.ndarray, at: float, sig: np.ndarray) -> None:
    i = int(at * SR)
    if i >= len(buf):
        return
    sig = sig[: len(buf) - i]
    buf[i:i + len(sig)] += sig


def _epiano(f: float, dur: float, vel: float) -> np.ndarray:
    t = np.arange(int((dur + 1.2) * SR)) / SR
    body = (np.sin(2 * np.pi * f * t)
            + 0.35 * np.exp(-3 * t) * np.sin(2 * np.pi * 2 * f * t)
            + 0.15 * np.exp(-6 * t) * np.sin(2 * np.pi * 3 * f * t)
            + 0.05 * np.exp(-9 * t) * np.sin(2 * np.pi * 4 * f * t)
            + 0.08 * np.exp(-25 * t) * np.sin(2 * np.pi * 7.1 * f * t))    # tine "bark"
    env = np.minimum(t / 0.004, 1) * np.exp(-1.1 * t)
    env *= np.clip((dur + 0.25 - t) / 0.25, 0, 1)                         # key release
    return vel * body * env


def _pad(f: float, dur: float, vel: float) -> np.ndarray:
    t = np.arange(int((dur + 1.5) * SR)) / SR
    sig = sum(np.sin(2 * np.pi * f * 2 ** (c / 1200) * t + ph) for c, ph in ((-7, 0), (0, 1.3), (6, 2.1)))
    sig += 0.25 * np.sin(2 * np.pi * 2 * f * t)
    env = np.minimum(t / 0.7, 1) * np.clip((dur + 1.2 - t) / 1.2, 0, 1)
    return vel * sig / 3 * env


def _pluck(f: float, dur: float, vel: float) -> np.ndarray:
    t = np.arange(int((dur + 0.4) * SR)) / SR
    sig = sum((1 / k) * np.exp(-(2 + k * 1.5) * t * 3) * np.sin(2 * np.pi * k * f * t) for k in range(1, 7))
    return vel * sig * np.minimum(t / 0.002, 1)


def _kick(soft: bool) -> np.ndarray:
    t = np.arange(int(0.45 * SR)) / SR
    f = 45 + 75 * np.exp(-t * 28)
    phase = 2 * np.pi * np.cumsum(f) / SR
    k = np.sin(phase) * np.exp(-t * (7 if soft else 9))
    k += 0.15 * np.exp(-t * 300) * np.random.default_rng(1).standard_normal(len(t))  # beater click
    return np.tanh(1.6 * k)


def _snare(rng, clap: bool) -> np.ndarray:
    t = np.arange(int(0.3 * SR)) / SR
    noise = rng.standard_normal(len(t))
    noise = noise - _lowpass(noise, 1200)
    if clap:   # three quick bursts
        env = sum(np.exp(-np.clip(t - d, 0, None) * 60) * (t >= d) for d in (0, 0.011, 0.022)) * 0.5
        env += np.exp(-t * 14) * (t >= 0.022)
        return 0.6 * noise * env
    body = 0.5 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25)
    return 0.55 * noise * np.exp(-t * 16) + body


def _hat(rng, open_: bool) -> np.ndarray:
    t = np.arange(int((0.25 if open_ else 0.06) * SR)) / SR
    noise = rng.standard_normal(len(t))
    noise = noise - _lowpass(noise, 7000)
    return 0.3 * noise * np.exp(-t * (14 if open_ else 70))


def _reverb(x: np.ndarray, seconds: float, rng) -> np.ndarray:
    """Stereo convolution reverb with a decaying-noise impulse (returns wet only)."""
    n = int(seconds * SR)
    t = np.arange(n) / SR
    out = np.zeros((len(x) + n - 1, 2))
    size = 1 << int(np.ceil(np.log2(len(x) + n)))
    X = np.fft.rfft(x, size)
    for ch in range(2):
        ir = rng.standard_normal(n) * np.exp(-t * 6.9 / seconds)
        ir = _lowpass(ir, 5000)
        ir /= np.sqrt(np.sum(ir ** 2))
        out[:, ch] = np.fft.irfft(X * np.fft.rfft(ir, size), size)[: len(out)]
    return out[: len(x)]


def _sweep_lowpass(x: np.ndarray, cutoff: np.ndarray, block: int = 2048) -> np.ndarray:
    """Lowpass with a per-sample cutoff (Hz), overlap-add FFT blocks. Works on mono."""
    hop = block // 2
    win = np.hanning(block)
    padded = np.concatenate([np.zeros(hop), x, np.zeros(block)])
    cut = np.concatenate([np.full(hop, cutoff[0]), cutoff, np.full(block, cutoff[-1])])
    out = np.zeros(len(padded))
    freqs = np.fft.rfftfreq(block, 1 / SR)
    for s in range(0, len(padded) - block, hop):
        mask = 1 / (1 + (freqs / cut[s + hop]) ** 4)
        out[s:s + block] += np.fft.irfft(np.fft.rfft(padded[s:s + block] * win) * mask, block)
    return out[hop:hop + len(x)]


def compose(dur: float, mood: str = "lofi", bpm: float | None = None, drop: float | None = None,
            seed: int = 7) -> tuple[np.ndarray, dict]:
    """Return ((samples, 2) audio, timing info). Audio runs 1.5 s past `dur` so a fade has room."""
    if mood not in MOODS:
        raise ValueError(f"Unknown mood '{mood}'. Choose: {', '.join(MOODS)}")
    m = MOODS[mood]
    bpm = bpm or m.bpm
    beat = 60.0 / bpm
    bar = 4 * beat
    total = dur + 1.5
    n = int(total * SR)
    rng = np.random.default_rng(seed)
    keys = np.zeros(n)
    bass = np.zeros(n)
    drums = np.zeros(n)
    kick_env = np.zeros(n)
    drop_t = 0.0 if drop is None else round(drop / beat) * beat  # snap to the nearest beat

    n_bars = int(np.ceil(total / bar))
    for b in range(n_bars):
        t0 = b * bar
        chord = m.chords[b % len(m.chords)]
        root = chord[0] - 12 if chord[0] >= 48 else chord[0]
        chord = [c + 12 * m.keys_octave for c in chord]
        # --- keys
        if m.keys == "epiano":
            for hit, length, vel in ((0.0, 2.4, 0.22), (2.5, 1.4, 0.14)):
                for j, note in enumerate(chord[1:] if hit else chord):
                    strum = j * 0.012
                    _add(keys, t0 + hit * beat + strum, _epiano(_hz(note), length * beat, vel * rng.uniform(0.85, 1)))
        elif m.keys == "pad":
            for note in chord:
                _add(keys, t0, _pad(_hz(note), bar, 0.16))
            bell = chord[-1] + 12 if b % 2 == 0 else chord[-2] + 12
            _add(keys, t0 + 2 * beat, _epiano(_hz(bell), beat, 0.05))
        else:  # pluck: 8th-note chord stabs, arpeggiated top
            for e in range(8):
                vel = 0.16 if e % 2 == 0 else 0.10
                for note in chord[1:]:
                    _add(keys, t0 + e * beat / 2, _pluck(_hz(note), beat / 2, vel))
        # --- bass (after the drop, or throughout for drum-less moods)
        if t0 + bar > drop_t:
            for hit, length in ((0, 1.6), (2.5, 1.2)) if m.drums else ((0, 3.8),):
                at = t0 + hit * beat
                if at >= drop_t - 1e-6 or not m.drums:
                    t = np.arange(int(length * beat * SR)) / SR
                    f = _hz(root - 12 if root >= 40 else root)
                    s = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)
                    env = np.minimum(t / 0.01, 1) * np.clip((length * beat - t) / 0.08, 0, 1)
                    _add(bass, at, np.tanh(1.5 * s * env) * 0.32)
        # --- drums
        if not m.drums:
            continue
        for e in range(8):           # eighth notes
            at = t0 + e * beat / 2 + (m.swing * beat / 2 if e % 2 else 0)
            if at < drop_t - 1e-6:
                continue
            if m.drums == "lofi":
                if e in (0, 3, 5):
                    _add(drums, at, 0.9 * _kick(True)); _add(kick_env, at, np.exp(-np.arange(int(0.3 * SR)) / SR * 12))
                if e in (2, 6):
                    _add(drums, at, 0.55 * _snare(rng, clap=False))
                _add(drums, at, (0.5 if e % 2 else 0.8) * _hat(rng, False))
            else:
                if e % 2 == 0:
                    _add(drums, at, _kick(False)); _add(kick_env, at, np.exp(-np.arange(int(0.3 * SR)) / SR * 12))
                if e in (2, 6):
                    _add(drums, at, 0.7 * _snare(rng, clap=True))
                _add(drums, at, 0.8 * _hat(rng, open_=e % 2 == 1))

    # Filter: muffled before the drop, opening over the last beat into it.
    cutoff = np.full(n, m.brightness)
    if drop is not None and drop_t > 0:
        ts = np.arange(n) / SR
        closed, ramp0 = 750.0, drop_t - beat
        ramp = np.clip((ts - ramp0) / beat, 0, 1) ** 2
        cutoff = np.where(ts < drop_t, closed * (m.brightness / closed) ** ramp, m.brightness)
    keys = _sweep_lowpass(keys, cutoff)
    drums = _lowpass(drums, m.brightness * 1.2)

    # Sidechain: keys duck a little under each kick so the groove breathes.
    keys *= 1 - 0.35 * np.clip(kick_env, 0, 1)

    stereo = np.zeros((n, 2))
    pan_lfo = 0.25 * np.sin(2 * np.pi * (bpm / 60 / 4) * np.arange(n) / SR)  # slow auto-pan, one cycle per bar
    stereo[:, 0] += keys * np.cos((pan_lfo + 1) * np.pi / 4)
    stereo[:, 1] += keys * np.sin((pan_lfo + 1) * np.pi / 4)
    stereo += _reverb(keys, 2.2 if m.keys == "pad" else 1.4, rng) * (0.45 if m.keys == "pad" else 0.28)
    stereo += bass[:, None] * 0.7
    stereo += drums[:, None] * 0.8
    if m.drums:
        stereo += _reverb(drums, 0.6, rng) * 0.08
    if m.vinyl:
        hiss = _lowpass(rng.standard_normal(n), 4000) * 0.006
        crackle = (rng.random(n) < 6 / SR) * rng.uniform(0.05, 0.25, n)
        crackle = _lowpass(crackle, 3000)
        stereo += (hiss + crackle)[:, None]

    # Gentle bus glue: soft clip, then peak at -1 dBFS (the render's loudness pass sets the level).
    stereo = np.tanh(stereo * 1.3) / np.tanh(1.3)
    stereo = _norm(stereo, -1.0)
    beats = [round(i * beat, 4) for i in range(int(dur / beat) + 1)]
    info = {"mood": mood, "bpm": bpm, "beat": round(beat, 4), "bar": round(bar, 4),
            "drop": round(drop_t, 4) if drop is not None else None,
            "beats": beats, "bars": beats[::4], "length": round(total, 3)}
    return stereo, info


def make_music(out: Path, dur: float, mood: str = "lofi", bpm: float | None = None,
               drop: float | None = None, seed: int = 7) -> dict:
    audio, info = compose(dur, mood, bpm, drop, seed)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_wav(out, audio)
    out.with_suffix(".json").write_text(json.dumps(info, indent=1))
    return info
