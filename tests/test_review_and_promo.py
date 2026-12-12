import json
import shutil
from pathlib import Path

from studio.motion import keyed
from studio.promo import build
from studio.review import detect_cuts

import numpy as np

FIX = Path(__file__).parent / "fixtures" / "astronaut.jpg"


def test_keyframes_carry_values_forward_like_after_effects():
    keys = [{"t": 0, "scale": 1.0}, {"t": 1.0, "scale": 1.1}, {"t": 1.4, "scale": 1.7, "zoomblur": 0.3, "ease": "linear"}]
    assert keyed(keys, 0.5)["zoomblur"] == 0.0          # not set yet: default, not the later key's value
    assert abs(keyed(keys, 1.2)["zoomblur"] - 0.15) < 1e-6
    keys = [{"t": 0, "roll": -25, "scale": 0.01}, {"t": 1, "scale": 1.0}]
    assert keyed(keys, 2)["roll"] == -25                 # held, as in AE


def test_cut_detector_finds_hard_cuts_not_motion():
    rng = np.random.default_rng(0)
    a = np.full((20, 160, 90), 60, np.float32) + rng.normal(0, 2, (20, 160, 90))
    b = np.full((20, 160, 90), 200, np.float32) + rng.normal(0, 2, (20, 160, 90))
    cuts, _ = detect_cuts(np.concatenate([a, b]), fps=10)
    assert cuts == [2.0]


def test_promo_brief_builds_bar_aligned_scenes_and_plan(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    for n in ("s1", "s2", "s3", "icon"):
        shutil.copy(FIX, raw / f"{n}.jpg")
    brief = {"name": "Demo", "icon": "raw/icon.jpg", "tagline": "One line.",
             "hook": {"lines": ["Why is", "this hard?"], "accent": ["hard?"]},
             "features": [{"screen": f"raw/s{i}.jpg", "lines": ["Feature", f"number {i}."]} for i in (1, 2, 3)],
             "outro": {"lines": ["so I", "built it."]}, "music": {"mood": "upbeat", "bpm": 120}}
    p = tmp_path / "brief.promo.json"
    p.write_text(json.dumps(brief))
    info = build(p)
    assert info["bar"] == 2.0 and abs(info["duration"] - 8.0) < 1e-6
    plan = json.loads((tmp_path / "plan.json").read_text())
    assert [s["src"] for s in plan["timeline"]] == ["a_hook", "b_phone", "c_fan", "d_outro", "e_end"]
    assert any(s["name"] == "impact" and abs(s["at"] - 2.0) < 1e-6 for s in plan["sfx"])   # drop on bar 2
    hook = json.loads((tmp_path / "scenes" / "a_hook.json").read_text())
    text = [l for l in hook["layers"] if l["type"] == "text"][0]
    assert text["at"] < 0                                 # hook text is already on screen at frame 0
