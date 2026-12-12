import json

import pytest

from studio.media import StudioError
from studio.plan import FORMATS, parse_plan


def base(media, **extra):
    raw = {"format": "reel", "sources": {"t": "talk.mp4", "b": "broll.mp4", "p": "photo.jpg"},
           "timeline": [{"src": "t", "in": 0, "out": 2}]}
    raw.update(extra)
    return raw


def test_minimal_plan_defaults(media):
    p = parse_plan(base(media), media)
    assert (p.width, p.height, p.fps) == (1080, 1920, 30)
    assert p.grade == "natural" and p.audio.loudness == -14
    assert p.duration == pytest.approx(2.0)


def test_formats_are_even_sizes():
    for w, h in FORMATS.values():
        assert w % 2 == 0 and h % 2 == 0


def test_transitions_overlap_and_speed(media):
    p = parse_plan(base(media, timeline=[
        {"src": "t", "in": 0, "out": 2},
        {"src": "b", "in": 0, "out": 2, "speed": 2, "transition": {"type": "fade", "dur": 0.5}},
        {"src": "p", "dur": 1.5, "transition": "dissolve"},
    ]), media)
    # 2 + 1 (2 s at 2x) + 1.5 - 0.5 - 0.4 (default)
    assert p.duration == pytest.approx(3.6)
    assert p.segment_starts() == pytest.approx([0, 1.5, 2.1])
    assert p.segments[2].motion == "kenburns-in"  # stills move by default


def test_helpful_errors(media):
    with pytest.raises(StudioError, match="unknown source"):
        parse_plan(base(media, timeline=[{"src": "nope"}]), media)
    with pytest.raises(StudioError, match="fit must be one of"):
        parse_plan(base(media, timeline=[{"src": "t", "fit": "zoomy"}]), media)
    with pytest.raises(StudioError, match="grade must be one of"):
        parse_plan(base(media, grade="sepia-ish"), media)
    with pytest.raises(StudioError, match="shorter than both"):
        parse_plan(base(media, timeline=[{"src": "t", "in": 0, "out": 1},
                                         {"src": "b", "in": 0, "out": 1, "transition": {"type": "fade", "dur": 1.0}}]),
                   media)


def test_out_clamped_to_source(media):
    p = parse_plan(base(media, timeline=[{"src": "t", "in": 1, "out": 99}]), media)
    assert p.segments[0].src_out == pytest.approx(3.0, abs=0.05)


def test_templates_are_valid(media, tmp_path):
    from studio.media import ROOT
    for tpl in (ROOT / "templates").glob("plan.*.json"):
        raw = json.loads(tpl.read_text())
        assert "timeline" in raw and "sources" in raw, tpl.name
