"""Multicam: angle choice, framing reach, cut points, and a real build from a talking clip."""
import json

import pytest

from studio.multicam import SHOTS, _reach, angle_segment, assign_angles, build_plan, cut_points


def test_angles_never_repeat_or_near_duplicate():
    shots = assign_angles(25)
    for a, b in zip(shots, shots[1:]):
        assert a != b
        p, q = SHOTS[a], SHOTS[b]
        same = p["step"] == q["step"] and (p.get("frame") or [0.5])[0] == (q.get("frame") or [0.5])[0] \
            and p.get("roll") == q.get("roll") and p.get("flip") == q.get("flip") and p.get("motion") == q.get("motion")
        assert not same, (a, b)


def test_reach_zooms_enough_to_place_face_on_a_third():
    # face right of centre in the source: putting it on the left third needs picture to its right
    z = _reach(0.36, 0.62, 1.0)
    window = 1.0 / z
    centre = 0.62 + (0.5 - 0.36) * window
    assert centre + window / 2 <= 1.0 + 1e-6
    assert _reach(0.5, 0.9, 1.0) == 1.0


def test_angle_segment_fields():
    seg = angle_segment("dutch", "cam", 1.0, 2.5, (0.3, 0.5, 0.4))
    assert seg["roll"] and seg["zoom"] >= SHOTS["dutch"]["floor"] and seg["mute"]
    assert angle_segment("mirror", "cam", 0, 1, (0.3, 0.5, 0.4))["flip"] is True
    assert "zoom" not in angle_segment("wide", "cam", 0, 1, None)


def test_every_mode_cut_points(media):
    assert cut_points(media / "talk.mp4", 0, 6, "every:2") == [2.0, 4.0]


def test_build_plan_keeps_one_continuous_moment(tmp_path, media):
    plan = build_plan(media / "talk.mp4", tmp_path / "plan.json", cut="every:1.5", captions=False, log=lambda *a: None)
    tl = plan["timeline"]
    assert len(tl) >= 2
    for a, b in zip(tl, tl[1:]):
        assert a["out"] == b["in"]                       # one continuous moment
    assert all(s["mute"] for s in tl) and plan["voiceover"][0]["file"] == "cam"
    from studio.plan import load_plan
    load_plan(tmp_path / "plan.json")                    # valid plan
    assert json.loads((tmp_path / "plan.json").read_text())["format"] == "reel"
