"""Offline voiceover with Piper (MIT licensed, runs on CPU, no account needed).

For the most natural, studio-grade voices, Claude can instead use the ElevenLabs connector when
it's connected (see .claude/skills/voiceover). This module is the always-available fallback.
"""
from __future__ import annotations

import urllib.request
import wave
from pathlib import Path

from .media import MODELS_DIR, StudioError, run

VOICES = {
    # name: (path in rhasspy/piper-voices, description)
    "en_US-lessac-medium": ("en/en_US/lessac/medium", "US English, female, clear and neutral (default)"),
    "en_US-ryan-high": ("en/en_US/ryan/high", "US English, male, warm narrator"),
    "en_US-amy-medium": ("en/en_US/amy/medium", "US English, female, bright"),
    "en_US-joe-medium": ("en/en_US/joe/medium", "US English, male, casual"),
    "en_US-hfc_female-medium": ("en/en_US/hfc_female/medium", "US English, female, energetic"),
    "en_US-hfc_male-medium": ("en/en_US/hfc_male/medium", "US English, male, energetic"),
    "en_GB-alba-medium": ("en/en_GB/alba/medium", "British English, female"),
    "en_GB-northern_english_male-medium": ("en/en_GB/northern_english_male/medium", "British English, male"),
    "hi_IN-pratham-medium": ("hi/hi_IN/pratham/medium", "Hindi, male"),
    "ur_PK-ayesha-medium": ("ur/ur_PK/ayesha/medium", "Urdu, female (if available)"),
}
BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
VOICE_DIR = MODELS_DIR / "piper"


def ensure_voice(name: str) -> Path:
    if name not in VOICES:
        raise StudioError(f"Unknown voice {name!r}. Voices: {', '.join(VOICES)}")
    model = VOICE_DIR / f"{name}.onnx"
    cfg = VOICE_DIR / f"{name}.onnx.json"
    if model.exists() and cfg.exists():
        return model
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    sub = VOICES[name][0]
    for target in (model, cfg):
        url = f"{BASE_URL}/{sub}/{target.name}"
        tmp = target.with_suffix(target.suffix + ".part")
        try:
            urllib.request.urlretrieve(url, tmp)
        except Exception as e:  # noqa: BLE001
            tmp.unlink(missing_ok=True)
            raise StudioError(f"Could not download voice {name} ({url}): {e}")
        tmp.rename(target)
    return model


def synthesize(text: str, out: str | Path, voice: str = "en_US-lessac-medium", speed: float = 1.0,
               pause: float = 0.25) -> Path:
    """Write a 48 kHz stereo WAV of `text`. speed > 1 talks faster. `pause` = seconds between sentences."""
    try:
        from piper import PiperVoice, SynthesisConfig
    except ImportError:
        raise StudioError("Offline voiceover needs Piper: run `scripts/setup.sh --full` "
                          "(or `.venv/bin/pip install piper-tts`).")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pv = PiperVoice.load(str(ensure_voice(voice)))
    raw = out.with_suffix(".raw.wav")
    cfg = SynthesisConfig(length_scale=1.0 / max(speed, 0.3), noise_scale=0.667, noise_w_scale=0.8)
    with wave.open(str(raw), "wb") as wf:
        pv.synthesize_wav(text, wf, syn_config=cfg)
    # resample to the project's 48 kHz stereo, trim leading/trailing silence, light polish
    run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af",
         "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
         "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
         "highpass=f=60,aresample=48000", "-ac", "2", "-c:a", "pcm_s16le", str(out)])
    raw.unlink(missing_ok=True)
    return out
