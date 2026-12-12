"""Built-in sound effects, synthesised from scratch (no samples, no licences to worry about).

Every sound is generated deterministically with numpy and cached as a 48 kHz stereo WAV under
assets/sfx/generated/. Use them in a plan with {"name": "whoosh", "at": 2.4}.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from .media import ROOT, StudioError

SR = 48000
CACHE = ROOT / "assets" / "sfx" / "generated"
VERSION = 1  # bump when the synthesis changes so caches refresh

DESCRIPTIONS = {
    "whoosh": "Air whoosh, 0.6 s, pans left to right. Transitions, things flying in.",
    "whoosh-long": "Slow, wide whoosh, 1.2 s. Big scene changes.",
    "swoosh": "Fast swoosh, 0.3 s. Text sliding in, quick cuts.",
    "swipe": "Very short swipe, 0.18 s. Whip pans, UI swipes.",
    "pop": "Cartoon pop. Titles, stickers, emoji appearing.",
    "bubble": "Rising bubble pop. Playful reveals.",
    "click": "Crisp UI click. Buttons, checkmarks, cursor taps.",
    "tap": "Soft tap. Subtle text appearances, typing accents.",
    "impact": "Deep cinematic boom with sub tail. Hook reveals, big statements.",
    "hit": "Punchy drum hit. Beat-synced cuts, punch-ins.",
    "riser": "2 s tension riser that stops dead. Put the end on the reveal.",
    "downlifter": "1.5 s falling sweep. Releasing tension after a drop.",
    "ding": "Bright bell ding. Correct answers, highlights, success.",
    "chime": "Two-note chime. Positive moments, intros.",
    "notification": "Phone-style double blip. Messages, DMs, comments.",
    "shutter": "Camera shutter. Freeze frames, photo moments.",
    "glitch": "Digital glitch burst. Glitch transitions, tech themes.",
    "typing": "Keyboard typing, ~1 s. Typewriter titles.",
    "heartbeat": "Two low thumps. Suspense.",
}


def _t(dur: float) -> np.ndarray:
    return np.arange(int(dur * SR)) / SR


def _env(n: int, attack: float, release: float, curve: float = 2.0) -> np.ndarray:
    """Attack/decay envelope over n samples; attack/release are fractions of the length."""
    x = np.linspace(0, 1, n)
    a = np.clip(x / max(attack, 1e-6), 0, 1)
    r = np.clip((1 - x) / max(release, 1e-6), 0, 1)
    return (a * r) ** curve


def _sweep_band(noise: np.ndarray, f_lo: np.ndarray, f_hi: np.ndarray, block: int = 1024) -> np.ndarray:
    """Time-varying band-pass via overlapping FFT blocks. f_lo/f_hi are per-sample cutoffs (Hz)."""
    hop = block // 2
    win = np.hanning(block)
    n = len(noise)
    padded = np.concatenate([noise, np.zeros(block)])
    out = np.zeros(len(padded))
    freqs = np.fft.rfftfreq(block, 1 / SR)
    for start in range(0, n, hop):
        seg = padded[start:start + block] * win
        mid = min(start + hop, n - 1)
        lo, hi = f_lo[mid], f_hi[mid]
        centre, width = (lo + hi) / 2, max(hi - lo, 50) / 2
        mask = np.exp(-0.5 * ((freqs - centre) / width) ** 2)
        out[start:start + block] += np.fft.irfft(np.fft.rfft(seg) * mask, block)
    return out[:n]


def _lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    spec *= 1 / (1 + (f / cutoff) ** 4)
    return np.fft.irfft(spec, len(x))


def _norm(x: np.ndarray, peak_db: float = -1.0) -> np.ndarray:
    m = np.max(np.abs(x)) or 1.0
    return x / m * 10 ** (peak_db / 20)


def _pan(mono: np.ndarray, pan: np.ndarray | float = 0.0) -> np.ndarray:
    """Equal-power pan. pan: -1 (left) .. 1 (right), scalar or per-sample."""
    p = (np.asarray(pan) + 1) * np.pi / 4
    return np.stack([mono * np.cos(p), mono * np.sin(p)], axis=1)


def _whoosh(dur: float, f0: float, f1: float, rng, pan_sweep: bool = True) -> np.ndarray:
    n = int(dur * SR)
    x = np.linspace(0, 1, n)
    shape = np.sin(np.pi * x) ** 1.5  # swell in the middle
    centre = f0 + (f1 - f0) * np.sin(np.pi * x)  # rises then falls, like something passing by
    noise = rng.standard_normal(n)
    y = _sweep_band(noise, centre * 0.6, centre * 1.6) * shape
    pan = np.linspace(-0.7, 0.7, n) if pan_sweep else 0.0
    return _pan(_norm(y), pan)


def synth(name: str) -> np.ndarray:
    """Return a (samples, 2) float array in -1..1."""
    rng = np.random.default_rng(sum(map(ord, name)) * 7919)  # deterministic per sound
    if name == "whoosh":
        return _whoosh(0.6, 300, 2500, rng)
    if name == "whoosh-long":
        return _whoosh(1.2, 200, 1800, rng)
    if name == "swoosh":
        return _whoosh(0.3, 800, 5000, rng)
    if name == "swipe":
        return _whoosh(0.18, 1500, 7000, rng)
    if name in ("pop", "bubble"):
        t = _t(0.12)
        f = 900 * np.exp(-t * 25) + 250 if name == "pop" else 250 + 1400 * (1 - np.exp(-t * 30))
        phase = 2 * np.pi * np.cumsum(f) / SR
        y = np.sin(phase) * np.exp(-t * 40)
        y[:int(0.002 * SR)] += rng.standard_normal(int(0.002 * SR)) * 0.4
        return _pan(_norm(y))
    if name in ("click", "tap"):
        t = _t(0.05)
        tone = 3200 if name == "click" else 1100
        y = np.sin(2 * np.pi * tone * t) * np.exp(-t * (180 if name == "click" else 120))
        burst = rng.standard_normal(len(t)) * np.exp(-t * 900)
        y = y * 0.6 + _lowpass(burst, 6000 if name == "click" else 2500) * 0.8
        return _pan(_norm(y, -3 if name == "click" else -6))
    if name == "impact":
        t = _t(1.6)
        f = 30 + 70 * np.exp(-t * 6)
        sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.2)
        crack = _lowpass(rng.standard_normal(len(t)), 1800) * np.exp(-t * 18)
        y = np.tanh((sub * 1.2 + crack * 0.5) * 1.8)
        return _pan(_norm(y))
    if name == "hit":
        t = _t(0.45)
        f = 48 + 110 * np.exp(-t * 30)
        kick = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)
        snap = _sweep_band(rng.standard_normal(len(t)), np.full(len(t), 1500.0), np.full(len(t), 6000.0)) * np.exp(-t * 25)
        y = np.tanh(kick * 1.5 + snap * 0.5)
        return _pan(_norm(y))
    if name in ("riser", "downlifter"):
        dur = 2.0 if name == "riser" else 1.5
        n = int(dur * SR)
        x = np.linspace(0, 1, n)
        if name == "downlifter":
            x = x[::-1]
        centre = 300 + 4000 * x ** 2
        noise = _sweep_band(rng.standard_normal(n), centre * 0.7, centre * 1.4)
        f = 150 + 900 * x ** 2
        tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.35
        amp = x ** 2.2 if name == "riser" else x ** 1.5
        y = (_norm(noise) + tone) * amp
        if name == "riser":
            y[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
        return _pan(_norm(y), np.sin(np.linspace(0, 6 * np.pi, n)) * 0.3)
    if name in ("ding", "chime"):
        def bell(freq: float, dur: float) -> np.ndarray:
            t = _t(dur)
            partials = [(1.0, 1.0, 3.0), (2.76, 0.5, 5.0), (5.4, 0.25, 8.0), (8.93, 0.12, 12.0)]
            y = sum(a * np.sin(2 * np.pi * freq * r * t) * np.exp(-t * d) for r, a, d in partials)
            y[: int(0.003 * SR)] *= np.linspace(0, 1, int(0.003 * SR))
            return y
        if name == "ding":
            return _pan(_norm(bell(1318.5, 1.4)))
        a, b = bell(1046.5, 1.2), bell(1568.0, 1.4)
        y = np.zeros(int(0.16 * SR) + len(b))
        y[: len(a)] += a
        y[int(0.16 * SR):] += b
        return _pan(_norm(y))
    if name == "notification":
        t = _t(0.09)
        blip = lambda f: np.sin(2 * np.pi * f * t) * _env(len(t), 0.05, 0.6, 1.0)
        gap = np.zeros(int(0.05 * SR))
        y = np.concatenate([blip(1320), gap, blip(1760), np.zeros(int(0.1 * SR))])
        return _pan(_norm(y, -3))
    if name == "shutter":
        def clk(dur: float, lo: float, hi: float) -> np.ndarray:
            n = int(dur * SR)
            t = np.arange(n) / SR
            return _sweep_band(rng.standard_normal(n), np.full(n, lo), np.full(n, hi)) * np.exp(-t * 120)
        y = np.concatenate([clk(0.05, 2000, 8000), np.zeros(int(0.045 * SR)), clk(0.08, 800, 4000) * 0.8])
        return _pan(_norm(y))
    if name == "glitch":
        parts = []
        for _ in range(9):
            n = int(rng.uniform(0.015, 0.06) * SR)
            t = np.arange(n) / SR
            f = rng.choice([180, 440, 880, 1760, 3520])
            sq = np.sign(np.sin(2 * np.pi * f * t))
            crushed = np.round(rng.standard_normal(n) * 3) / 3
            parts.append((sq * 0.6 + crushed * 0.4) * rng.uniform(0.4, 1.0))
            parts.append(np.zeros(int(rng.uniform(0, 0.025) * SR)))
        y = np.concatenate(parts)
        return _pan(_norm(_lowpass(y, 9000)), rng.uniform(-0.5, 0.5))
    if name == "typing":
        y = np.zeros(int(1.1 * SR))
        pos = 0.02
        while pos < 1.0:
            n = int(0.04 * SR)
            t = np.arange(n) / SR
            k = _lowpass(rng.standard_normal(n), rng.uniform(3000, 6000)) * np.exp(-t * rng.uniform(150, 260))
            k += np.sin(2 * np.pi * rng.uniform(1800, 2600) * t) * np.exp(-t * 300) * 0.3
            i = int(pos * SR)
            y[i:i + n] += k * rng.uniform(0.5, 1.0)
            pos += rng.uniform(0.06, 0.14)
        return _pan(_norm(y, -4))
    if name == "heartbeat":
        def thump() -> np.ndarray:
            t = _t(0.25)
            return np.sin(2 * np.pi * (45 + 30 * np.exp(-t * 20)) * t) * np.exp(-t * 14)
        y = np.concatenate([thump(), np.zeros(int(0.08 * SR)), thump() * 0.7, np.zeros(int(0.3 * SR))])
        return _pan(_norm(np.tanh(y * 1.5)))
    raise StudioError(f"Unknown sound effect {name!r}. Built-in: {', '.join(sorted(DESCRIPTIONS))}")


def write_wav(path: Path, stereo: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def sfx_path(name: str) -> Path:
    """Path to the cached WAV for a built-in effect, generating it on first use."""
    if name not in DESCRIPTIONS:
        raise StudioError(f"Unknown sound effect {name!r}. Built-in: {', '.join(sorted(DESCRIPTIONS))}")
    path = CACHE / f"{name}.v{VERSION}.wav"
    if not path.exists():
        write_wav(path, synth(name))
    return path


def generate_all() -> list[Path]:
    return [sfx_path(n) for n in DESCRIPTIONS]
