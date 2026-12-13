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


@needs_ffmpeg
def test_iphone_hdr_footage_is_tone_mapped(media):
    """iPhones record HDR (HLG). It must come out as normal-looking SDR, not washed out."""
    import subprocess

    import numpy as np

    from studio.qc import grab_frame
    hdr = media / "hdr.mov"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=1",
                    "-vf", "format=yuv420p10le",  # tagged as HLG below, like an iPhone clip
                    "-c:v", "libx265", "-x265-params", "log-level=error", "-color_trc", "arib-std-b67",
                    "-color_primaries", "bt2020", "-colorspace", "bt2020nc", "-tag:v", "hvc1", str(hdr)], check=True)
    assert probe(hdr).is_hdr
    plan = {"format": {"width": 360, "height": 640}, "sources": {"h": "hdr.mov"},
            "timeline": [{"src": "h", "speed": 0.5}], "grade": "none", "output": "out/hdr.mp4"}
    (media / "hdr.json").write_text(json.dumps(plan))
    out = render(media / "hdr.json", log=lambda *_: None)
    assert not probe(out).is_hdr and probe(out).duration == pytest.approx(2.0, abs=0.1)
    frame = grab_frame(out, 0.5, 180)
    assert 40 < float(np.mean(frame)) < 220   # sane SDR brightness
    assert report(out)["notes"] == [] or "Silent" in report(out)["notes"][0]


def _pixel_as_a_phone_sees_it(path, t=0.3):
    """Decode by the file's own colour tags (as phones and browsers do) and read the centre pixel."""
    import subprocess
    info = probe(path)
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1",
                          "-vf", "scale=in_color_matrix=auto,format=rgb24", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    i = ((info.height // 2) * info.width + info.width // 2) * 3
    return tuple(raw[i:i + 3])


@needs_ffmpeg
def test_brand_colours_survive_motion_and_render(media):
    """#DC2626 must play back as #DC2626, through a motion scene and through the full timeline render."""
    import numpy as np
    from studio.motion import render_scene
    scene = media / "red.json"
    scene.write_text(json.dumps({"size": [240, 432], "fps": 30, "dur": 1.0, "grain": 0,
                                 "bg": {"type": "solid", "color": "#DC2626"}, "layers": []}))
    clip = media / "red.mp4"
    render_scene(scene, clip, log=lambda *_: None)
    want = np.array([220, 38, 38])
    assert np.abs(np.array(_pixel_as_a_phone_sees_it(clip)) - want).max() <= 4
    plan = {"format": {"width": 240, "height": 432}, "sources": {"r": "red.mp4"},
            "timeline": [{"src": "r", "fit": "cover", "mute": True}], "grade": "none", "output": "out/red.mp4"}
    (media / "red_plan.json").write_text(json.dumps(plan))
    out = render(media / "red_plan.json", log=lambda *_: None)
    assert np.abs(np.array(_pixel_as_a_phone_sees_it(out)) - want).max() <= 5
