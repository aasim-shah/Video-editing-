"""Colour grades as ffmpeg filter chains, plus the finishing pass (vignette, grain, sharpen...).

Each grade is built the way a colourist works: balance -> contrast curve -> colour cast -> saturation.
Use "lut:path/to/file.cube" as a grade to apply any 3D LUT instead.
"""
from __future__ import annotations

from pathlib import Path

GRADES: dict[str, dict] = {
    "none": {"desc": "No grading", "chain": []},
    "natural": {
        "desc": "Gentle polish: a touch of contrast and colour. Safe default for any footage.",
        "chain": ["eq=contrast=1.04:saturation=1.06"],
    },
    "cinematic": {
        "desc": "Teal shadows, warm skin and highlights, soft S-curve. The classic film look.",
        "chain": [
            # tuned on real skin: teal in the shadows, only a light warm push in mids/highlights
            "colorbalance=rs=-0.05:gs=-0.01:bs=0.06:rm=0.015:gm=0:bm=-0.015:rh=0.03:gh=0.005:bh=-0.03",
            "curves=all='0/0.02 0.25/0.21 0.5/0.5 0.75/0.80 1/0.98'",
            "eq=saturation=0.92",
        ],
    },
    "warm": {
        "desc": "Warm, friendly and inviting. Great for lifestyle, food and people.",
        "chain": ["colortemperature=temperature=5000:mix=0.6", "eq=contrast=1.04:saturation=1.08"],
    },
    "golden": {
        "desc": "Golden-hour glow: strong warmth, lifted mids, soft highlights.",
        "chain": [
            "colortemperature=temperature=4300:mix=0.7",
            "curves=all='0/0.02 0.5/0.54 1/0.97'",
            "eq=saturation=1.1",
        ],
    },
    "cool": {
        "desc": "Clean, cool and modern. Tech, cities, winter.",
        "chain": ["colortemperature=temperature=8000:mix=0.5", "eq=contrast=1.05:saturation=0.98"],
    },
    "moody": {
        "desc": "Dark and desaturated with teal shadows and a matte black. Drama and storytelling.",
        "chain": [
            "curves=all='0/0.05 0.3/0.22 0.6/0.55 1/0.92'",
            "colorbalance=rs=-0.04:bs=0.06:rh=0.03:bh=-0.02",
            "eq=saturation=0.78",
        ],
    },
    "punchy": {
        "desc": "Bold contrast and vivid colour that pops on a phone screen.",
        "chain": ["curves=all='0/0 0.25/0.2 0.5/0.5 0.75/0.82 1/1'", "eq=saturation=1.28", "unsharp=5:5:0.4"],
    },
    "film": {
        "desc": "Analogue film emulation: lifted blacks, rolled-off highlights, muted warm palette.",
        "chain": [
            "curves=r='0/0.06 0.5/0.52 1/0.95':g='0/0.05 0.5/0.5 1/0.94':b='0/0.08 0.5/0.47 1/0.9'",
            "eq=saturation=0.88",
        ],
    },
    "vintage": {
        "desc": "Faded retro print with warm cast.",
        "chain": ["curves=preset=vintage", "eq=saturation=0.85:contrast=0.97"],
    },
    "bright": {
        "desc": "Bright and airy: lifted exposure, soft contrast, clean whites.",
        "chain": ["eq=brightness=0.035:gamma=1.06:contrast=0.97:saturation=0.96",
                  "colortemperature=temperature=7000:mix=0.25"],
    },
    "pastel": {
        "desc": "Soft pastel: low contrast, gentle pink-lilac tint.",
        "chain": ["curves=all='0/0.1 1/0.95'", "colorbalance=rm=0.03:bm=0.04:gm=-0.02", "eq=saturation=0.82"],
    },
    "bw": {
        "desc": "Clean black and white with gentle contrast.",
        "chain": ["hue=s=0", "curves=all='0/0 0.25/0.22 0.75/0.8 1/1'"],
    },
    "noir": {
        "desc": "High-contrast black and white with crushed shadows.",
        "chain": ["hue=s=0", "curves=all='0/0 0.3/0.15 0.7/0.85 1/1'", "eq=contrast=1.1"],
    },
}


def is_valid_grade(name: str) -> bool:
    return name in GRADES or name.startswith("lut:")


def grade_filters(name: str, base_dir: Path | None = None) -> list[str]:
    if name.startswith("lut:"):
        p = Path(name[4:]).expanduser()
        if not p.is_absolute() and base_dir is not None:
            p = base_dir / p
        return [f"lut3d=file='{_escape_path(p)}'"]
    return list(GRADES[name]["chain"])


def finish_filters(finish, width: int, height: int, duration: float) -> list[str]:
    out = []
    if finish.sharpen > 0:
        out.append(f"unsharp=5:5:{0.3 + finish.sharpen * 0.9:.2f}:5:5:0")
    if finish.vignette > 0:
        # angle: PI/5 is subtle, PI/2.6 is heavy
        angle = 0.55 + finish.vignette * 0.65
        out.append(f"vignette=angle={angle:.3f}")
    if finish.grain > 0:
        out.append(f"noise=alls={int(4 + finish.grain * 16)}:allf=t")
    if finish.letterbox > 0:
        bar = int(height * finish.letterbox) // 2 * 2
        out.append(f"drawbox=x=0:y=0:w=iw:h={bar}:color=black:t=fill")
        out.append(f"drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:color=black:t=fill")
    if finish.fade_in > 0:
        out.append(f"fade=t=in:st=0:d={finish.fade_in:.3f}")
    if finish.fade_out > 0:
        out.append(f"fade=t=out:st={max(duration - finish.fade_out, 0):.3f}:d={finish.fade_out:.3f}")
    return out


def _escape_path(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
