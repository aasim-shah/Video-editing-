"""End-to-end renders (a few seconds each)."""
import json

import pytest

from conftest import needs_ffmpeg
from studio.media import probe
from studio.qc import contact_sheet, report
from studio.render import render


@needs_ffmpeg
def test_full_render_hits_delivery_specs(media):
    plan = {
        "format": {"width": 360, "height": 640}, "fps": 30, "grade": "cinematic",
        "sources": {"t": "talk.mp4", "b": "broll.mp4", "p": "photo.jpg", "m": "music.m4a"},
        "timeline": [
            {"src": "t", "in": 0, "out": 1.5, "fit": "track", "punch": [{"start": 0.8, "end": 1.5, "scale": 1.3}]},
            {"src": "b", "in": 0, "out": 1.2, "fit": "blur", "transition": {"type": "whip-left", "dur": 0.2}},
            {"src": "p", "dur": 1.0, "motion": "kenburns-in", "transition": {"type": "fade", "dur": 0.25}},
            {"src": "t", "in": 1.5, "out": 2.5, "motion": "shake"},
        ],
        "titles": [{"text": "Hook line", "start": 0, "end": 1.2, "style": "hook", "anim": "pop"}],
        "captions": {"source": "caps.srt", "style": "karaoke"},
        "music": {"file": "m", "gain_db": -18},
        "sfx": [{"name": "whoosh", "at": 1.3}, {"name": "pop", "at": 0.1}],
        "finish": {"vignette": 0.3, "fade_out": 0.3},
        "output": "out/test.mp4",
    }
    (media / "plan.json").write_text(json.dumps(plan))
    out = render(media / "plan.json", log=lambda *_: None)
    info = probe(out)
    assert (info.width, info.height) == (360, 640)
    assert info.duration == pytest.approx(1.5 + 1.2 + 1.0 + 1.0 - 0.2 - 0.25, abs=0.08)
    r = report(out)
    assert r["video"]["codec"] == "h264" and r["video"]["pix_fmt"] == "yuv420p"
    assert r["audio"]["integrated_lufs"] == pytest.approx(-14, abs=1.0)
    assert r["audio"]["true_peak_dbfs"] <= -0.5
    assert out.with_suffix(".srt").exists()
    sheet = contact_sheet(out, media / "sheet.jpg", count=4)
    assert sheet.stat().st_size > 5000


@needs_ffmpeg
def test_draft_render_is_half_size(media):
    plan = {"format": "square", "sources": {"b": "broll.mp4"}, "timeline": [{"src": "b", "fit": "contain"}],
            "output": "out/sq.mp4"}
    (media / "sq.json").write_text(json.dumps(plan))
    out = render(media / "sq.json", draft=True, log=lambda *_: None)
    assert out.name == "sq_draft.mp4"
    assert (probe(out).width, probe(out).height) == (540, 540)
