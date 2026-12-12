import wave

import numpy as np
import pytest

from studio.analyze import autocut, beats
from studio.segments import atempo_chain
from studio.sfx import DESCRIPTIONS, SR, synth, write_wav


@pytest.mark.parametrize("speed", [0.25, 0.4, 0.75, 1.0, 1.5, 2.0, 3.3, 8.0])
def test_atempo_chain_limits(speed):
    chain = atempo_chain(speed)
    factors = [float(f.split("=")[1]) for f in chain]
    assert all(0.5 <= f <= 2.0 for f in factors)
    assert np.prod(factors) == pytest.approx(speed, rel=1e-4)


@pytest.mark.parametrize("name", sorted(DESCRIPTIONS))
def test_every_sfx_synthesises_cleanly(name):
    x = synth(name)
    assert x.ndim == 2 and x.shape[1] == 2
    assert 0.03 * SR < len(x) < 3 * SR
    assert np.isfinite(x).all() and 0.3 < np.abs(x).max() <= 1.0


def test_beats_on_click_track(tmp_path):
    bpm = 120
    n = SR * 8
    y = np.zeros(n)
    t = np.arange(int(0.02 * SR)) / SR
    click = np.sin(2 * np.pi * 1000 * t) * np.exp(-t * 200)
    for k in range(int(8 * bpm / 60)):
        i = int(k * 60 / bpm * SR)
        y[i:i + len(click)] += click[: n - i]
    y += np.random.default_rng(0).standard_normal(n) * 0.01
    p = tmp_path / "click.wav"
    write_wav(p, np.stack([y, y], axis=1) * 0.8)
    r = beats(p)
    assert abs(r["bpm"] - bpm) < 2
    grid = np.array(r["beats"][1:-1])
    assert np.abs(grid - np.round(grid * 2) / 2).max() < 0.05


def test_autocut_closes_gaps_and_drops_fillers(media):
    words = [{"w": "Hello", "s": 0.1, "e": 0.5}, {"w": "um", "s": 0.6, "e": 0.8},
             {"w": "world", "s": 2.0, "e": 2.5}]
    r = autocut(media / "talk.mp4", words)
    assert r["fillers_removed"] == ["um@0.60"]
    assert len(r["keep"]) == 2
    assert r["keep"][0]["out"] < 1.0 and r["keep"][1]["in"] > 1.5


def test_music_bed_is_on_grid_and_beat_tracker_agrees(tmp_path):
    from studio.analyze import beats
    from studio.music import MOODS, make_music
    out = tmp_path / "bed.wav"
    info = make_music(out, 10.0, "lofi", bpm=96, drop=4.4)
    assert info["beat"] == 0.625 and info["drop"] == 4.375      # drop snaps to the nearest beat
    assert info["bars"][:3] == [0.0, 2.5, 5.0]
    with wave.open(str(out)) as w:
        assert w.getnframes() / w.getframerate() == pytest.approx(11.5, abs=0.01)
    found = beats(out)
    assert found["bpm"] == pytest.approx(96, rel=0.03) or found["bpm"] == pytest.approx(192, rel=0.03)
    for mood in MOODS:
        make_music(tmp_path / f"{mood}.wav", 3.0, mood)
