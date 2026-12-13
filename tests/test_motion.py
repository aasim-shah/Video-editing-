import json

import numpy as np

from studio.media import probe
from studio.motion import EASE, keyed, project, render_scene


def test_keyframes_ease_and_hold():
    keys = [{"t": 0, "x": 0.0}, {"t": 1, "x": 1.0, "ease": "linear"}]
    assert keyed(keys, -1)["x"] == 0.0 and keyed(keys, 2)["x"] == 1.0
    assert keyed(keys, 0.5)["x"] == 0.5
    assert keyed(keys, 0.5)["scale"] == 1.0          # untouched props keep defaults
    for name, f in EASE.items():
        assert abs(f(0.0)) < 1e-6 and abs(f(1.0) - 1) < 1e-6, name


def test_projection_is_centred_and_shrinks_with_depth():
    s = dict(x=0.5, y=0.5, z=0.0, scale=1.0, yaw=0.0, pitch=0.0, roll=0.0)
    p = project(100, 200, s, 1000, 1000)
    assert np.allclose(p.mean(0), [500, 500], atol=0.5)
    far = project(100, 200, dict(s, z=1.0), 1000, 1000)
    assert np.ptp(far[:, 0]) < np.ptp(p[:, 0])


def test_scene_renders_phone_text_and_image(tmp_path):
    from pathlib import Path
    fx = Path(__file__).parent / "fixtures" / "astronaut.jpg"
    scene = {"size": [180, 320], "fps": 10, "dur": 0.6,
             "bg": {"type": "glow", "base": "#F4F5FC", "glows": [["#FF6A32", 0.1, 0.1, 0.6]]},
             "layers": [
                 {"type": "phone", "width": 0.5, "screens": [[str(fx), 0], [str(fx), 0.3]],
                  "keys": [{"t": 0, "y": 1.4, "pitch": 40}, {"t": 0.4, "y": 0.6, "ease": "expo"}]},
                 {"type": "text", "lines": ["Every photo.", "One place."], "accent": ["place."], "y": 0.15},
                 {"type": "text", "lines": ["boxed line"], "box": "#14151A", "color": "#FFFFFF", "y": 0.85},
                 {"type": "image", "file": str(fx), "width": 0.2,
                  "keys": [{"t": 0, "scale": 0.01}, {"t": 0.3, "scale": 1, "ease": "back"}]}]}
    path = tmp_path / "scene.json"
    path.write_text(json.dumps(scene))
    out = render_scene(path, tmp_path / "scene.mp4", log=lambda *a: None)
    info = probe(out)
    assert (info.width, info.height) == (180, 320)
    assert abs(info.duration - 0.6) < 0.15


def test_framing_flags_layers_resting_past_the_edge():
    import numpy as np
    from studio.motion import framing_issues
    W, H = 1080, 1920
    card = np.zeros((300, 600, 4))
    inside = {"type": "image", "keys": [{"t": 0, "x": 0.5, "y": 0.5}]}
    cut = {"type": "image", "file": "w.png", "keys": [{"t": 0, "x": 0.2, "y": 0.5}]}          # 600 px wide at x=216
    flying = {"type": "image", "keys": [{"t": 0, "x": -0.5, "y": 0.5}, {"t": 0.3, "x": 0.5, "y": 0.5, "ease": "expo"}]}
    wipe = {"type": "image", "bleed": True, "keys": [{"t": 0, "x": 0.2, "y": 0.5}]}
    assert framing_issues([("image", card, inside)], W, H, 1.0) == []
    issues = framing_issues([("image", card, cut)], W, H, 1.0)
    assert issues and issues[0]["edge"] == "left" and issues[0]["layer"] == "w.png"
    assert framing_issues([("image", card, flying)], W, H, 1.0) == []      # settles inside
    assert framing_issues([("image", card, wipe)], W, H, 1.0) == []


def test_popping_words_never_swallow_the_space_between_them():
    from studio.motion import _text_layer
    W, H = 1080, 1920
    draw = _text_layer({"type": "text", "lines": ["on paper?"], "accent": ["paper?"], "at": 0, "y": 0.5,
                        "size": 0.15, "color": "#000000", "accent_color": "#000000", "anim": "pop"}, W, H)
    settled = np.ones((H, W, 3), np.float32)
    draw(settled, 3.0)
    ink = settled.sum(2) < 1.5
    cols = np.where(ink.any(0))[0]
    i = int(np.argmax(np.diff(cols)))                   # the widest gap is the space between the words
    g0, g1 = cols[i] + 1, cols[i + 1] - 1
    assert g1 - g0 > 20, "expected a visible space between the words"
    for t in np.arange(0.0, 1.2, 1 / 30):
        c = np.ones((H, W, 3), np.float32)
        draw(c, float(t))
        m = int((g1 - g0) * 0.25)                       # the bounce may eat a quarter of the space, no more
        mid = (c[:, g0 + m:g1 - m].sum(2) < 1.5).any()
        assert not mid, f"words touch at t={t:.2f}s"
