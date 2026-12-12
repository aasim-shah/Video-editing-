"""Cover images (Reel cover / thumbnail): a strong frame + big, readable title."""
from __future__ import annotations

import textwrap
from pathlib import Path

import numpy as np

from .media import FONTS_DIR
from .qc import grab_frame


def make_cover(video: str | Path, out: str | Path, t: float, title: str = "", brand: dict | None = None,
               size: tuple[int, int] = (1080, 1920), accent_words: list[str] | None = None,
               position: str = "upper") -> Path:
    """Render a cover. Keep the title inside the 1080x1440 centre: Instagram's profile grid crops to 3:4."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    brand = brand or {}
    W, H = size
    frame = grab_frame(Path(video), t, width=W)
    img = Image.fromarray(frame[:, :, ::-1]).convert("RGB")
    # cover-crop to the requested size
    sc = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * sc + 0.5), int(img.height * sc + 0.5)), Image.LANCZOS)
    x0, y0 = (img.width - W) // 2, (img.height - H) // 2
    img = img.crop((x0, y0, x0 + W, y0 + H))
    if title:
        # soft gradient behind the text for legibility
        grad = np.zeros((H, W), np.float32)
        ys = np.linspace(0, 1, H)[:, None]
        centre = {"upper": 0.3, "center": 0.5, "lower": 0.7}.get(position, 0.3)
        grad[:] = np.clip(1 - np.abs(ys - centre) / 0.28, 0, 1) * 0.55
        shade = Image.fromarray((grad * 255).astype(np.uint8))
        img = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), img, shade)
        draw = ImageDraw.Draw(img)
        font_path = FONTS_DIR / "Montserrat-Black.ttf"
        accent = brand.get("accent", "#FFD400")
        accent_words = {w.lower() for w in (accent_words or [])}
        text = title.upper()
        size_px = int(W * 0.105)
        lines = []
        while size_px > 40:
            font = ImageFont.truetype(str(font_path), size_px)
            chars = max(int(W * 0.84 / (size_px * 0.62)), 4)
            lines = textwrap.wrap(text, chars)
            if len(lines) <= 4 and all(draw.textlength(ln, font=font) <= W * 0.86 for ln in lines):
                break
            size_px -= 6
        line_h = int(size_px * 1.12)
        block_h = line_h * len(lines)
        y = int(H * centre - block_h / 2)
        stroke = max(size_px // 14, 3)
        for ln in lines:
            words = ln.split(" ")
            widths = [draw.textlength(w + " ", font=font) for w in words]
            x = (W - (sum(widths) - draw.textlength(" ", font=font))) / 2
            for w, wd in zip(words, widths):
                key = "".join(c for c in w.lower() if c.isalnum() or c == "'")
                fill = accent if key in accent_words else "#FFFFFF"
                draw.text((x, y), w, font=font, fill=fill, stroke_width=stroke, stroke_fill="#000000")
                x += wd
            y += line_h
        img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=40, threshold=2))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=92)
    return out
