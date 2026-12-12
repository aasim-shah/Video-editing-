"""Animated titles and word-by-word captions, written as an ASS subtitle file and burned in by libass.

ASS gives us real typography (outlines, shadows, boxes, per-word colour, karaoke fills) and
animation (pop, punch, slide, typewriter, word-by-word) that renders fast inside ffmpeg.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from .plan import Captions, Plan, Title

FILLERS = {"um", "uh", "uhm", "umm", "erm", "er", "ah", "hmm", "mm", "mhm"}

POSITIONS = {
    "top": (0.5, 0.18), "upper": (0.5, 0.30), "center": (0.5, 0.5), "middle": (0.5, 0.5),
    "lower": (0.5, 0.66), "bottom": (0.5, 0.78),
    "top-left": (0.08, 0.16), "top-right": (0.92, 0.16), "bottom-left": (0.08, 0.80), "bottom-right": (0.92, 0.80),
    "left": (0.08, 0.5), "right": (0.92, 0.5),
}


def type_unit(W: int, H: int) -> float:
    """Type scale: equals the frame height for 9:16, and stays proportionate for 4:5, 1:1 and 16:9."""
    return (W * H) ** 0.5 * 4 / 3


def ass_color(hex_color: str, alpha: int = 0) -> str:
    c = hex_color.lstrip("#")
    return f"&H{alpha:02X}{c[4:6]}{c[2:4]}{c[0:2]}".upper()


def ass_time(t: float) -> str:
    t = max(t, 0.0)
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def clean_text(s: str) -> str:
    s = s.replace("\\", "/").replace("{", "(").replace("}", ")")
    return s.replace("\r", "").replace("\n", "\\N")


# ---- styles ---------------------------------------------------------------------------------

@dataclass
class Style:
    name: str
    font: str
    size: float            # fraction of frame height
    color: str = "#FFFFFF"
    outline_color: str = "#000000"
    back_color: str = "#000000"
    back_alpha: int = 0x80
    bold: bool = True
    outline: float = 0.0   # fraction of frame height
    shadow: float = 0.0
    border_style: int = 1  # 1 = outline + shadow, 3 = opaque box
    spacing: float = 0.0
    align: int = 5
    uppercase: bool = False

    def line(self, H: int, W: int) -> str:
        U = type_unit(W, H)
        return ",".join(str(x) for x in [
            self.name, self.font, round(self.size * U), ass_color(self.color), ass_color(self.color),
            ass_color(self.outline_color), ass_color(self.back_color, self.back_alpha),
            -1 if self.bold else 0, 0, 0, 0, 100, 100, round(self.spacing * U, 1), 0, self.border_style,
            round(self.outline * U, 1), round(self.shadow * U, 1), self.align,
            round(W * 0.08), round(W * 0.08), round(H * 0.05), 1,
        ])


def title_style(t: Title, brand: dict) -> tuple[Style, dict]:
    """Return (style, extras) for a title, applying brand colours and fonts."""
    accent = t.accent or brand.get("accent", "#FFD400")
    primary = t.color or brand.get("text_color", "#FFFFFF")
    head_font = brand.get("headline_font", "Montserrat Black")
    presets = {
        "hook": Style("hook", head_font, 0.062, primary, outline=0.0045, shadow=0.003, uppercase=True),
        "headline": Style("headline", head_font, 0.052, primary, outline=0.004, shadow=0.0025, uppercase=True),
        "subtitle": Style("subtitle", "Montserrat SemiBold", 0.034, primary, outline=0.0025, shadow=0.002),
        "lower-third": Style("lower-third", "Montserrat ExtraBold", 0.036, primary, outline_color=brand.get("primary", "#111111"),
                             border_style=3, outline=0.012, align=4),
        "label": Style("label", "Montserrat ExtraBold", 0.03, "#111111", outline_color=accent, border_style=3,
                       outline=0.009, uppercase=True),
        "kinetic": Style("kinetic", head_font, 0.068, primary, outline=0.005, shadow=0.003, uppercase=True),
        "cta": Style("cta", "Montserrat Black", 0.036, "#111111", outline_color=accent, border_style=3, outline=0.014,
                     uppercase=True),
        "big-number": Style("big-number", "Anton", 0.17, accent, outline=0.005, shadow=0.004),
        "quote": Style("quote", "Playfair Display", 0.048, primary, bold=False, outline=0.0, shadow=0.004),
        "chapter": Style("chapter", "Bebas Neue", 0.095, primary, bold=False, outline=0.0, shadow=0.004, spacing=0.004,
                         uppercase=True),
    }
    st = presets[t.style]
    if t.font:
        st.font = t.font
    if t.size:
        st.size = float(t.size)
    if t.box is True and st.border_style != 3:
        st.border_style, st.outline_color, st.outline = 3, brand.get("primary", "#111111"), st.size * 0.22
    elif t.box is False and st.border_style == 3:
        st.border_style, st.outline = 1, st.size * 0.08
        if st.color == "#111111":
            st.color = "#FFFFFF"
    if t.uppercase is not None:
        st.uppercase = t.uppercase
    st.name = f"T{id(t) % 100000}"
    return st, {"accent": accent, "primary": st.color}


def caption_style(c: Captions) -> Style:
    base = dict(font=c.font if c.font != "Montserrat" else "Montserrat Black", size=c.size, color=c.color,
                uppercase=c.uppercase, align=5)
    s = c.style
    if s == "bold-pop":
        return Style("caption", outline=c.size * 0.12, shadow=c.size * 0.06, **base)
    if s == "karaoke":
        return Style("caption", outline=c.size * 0.10, shadow=c.size * 0.05, **base)
    if s == "boxed":
        return Style("caption", border_style=3, outline=c.size * 0.22, outline_color="#000000",
                     **{**base, "font": "Montserrat ExtraBold" if c.font == "Montserrat" else c.font})
    if s == "neon":
        return Style("caption", outline=c.size * 0.07, outline_color=c.highlight, shadow=0, **base)
    if s == "minimal":
        return Style("caption", outline=0, shadow=c.size * 0.05, back_alpha=0x60,
                     **{**base, "font": "Montserrat SemiBold" if c.font == "Montserrat" else c.font})
    # clean
    return Style("caption", outline=c.size * 0.05, shadow=c.size * 0.05,
                 **{**base, "font": "Montserrat Bold" if c.font == "Montserrat" else c.font})


# ---- titles ---------------------------------------------------------------------------------

def _pos(pos, W: int, H: int) -> tuple[int, int]:
    if isinstance(pos, (list, tuple)):
        x, y = float(pos[0]), float(pos[1])
    else:
        x, y = POSITIONS.get(pos, POSITIONS["center"])
    return round(x * W), round(y * H)


def _words_markup(words: list[str], highlight: set[str], accent: str, primary: str, hidden_from: int | None = None) -> str:
    out = []
    for i, w in enumerate(words):
        key = re.sub(r"[^\w']", "", w.lower())
        tags = ""
        if hidden_from is not None and i >= hidden_from:
            tags += r"\alpha&HFF&"
        if key in highlight:
            tags += rf"\c{ass_color(accent)}"
        if tags:
            reset = (r"\alpha&H00&" if hidden_from is not None and i >= hidden_from else "") + (
                rf"\c{ass_color(primary)}" if key in highlight else "")
            out.append("{" + tags + "}" + clean_text(w) + "{" + reset + "}")
        else:
            out.append(clean_text(w))
    return " ".join(out)


def title_events(t: Title, st: Style, extra: dict, W: int, H: int) -> list[str]:
    x, y = _pos(t.pos, W, H)
    text = t.text.upper() if st.uppercase else t.text
    # keep explicit line breaks
    lines = text.split("\n")
    an = st.align
    if isinstance(t.pos, str) and t.pos.endswith("-left") or t.pos == "left":
        an = 4
    elif isinstance(t.pos, str) and (t.pos.endswith("-right") or t.pos == "right"):
        an = 6
    pos_tag = rf"\an{an}\pos({x},{y})"
    dur_ms = int((t.end - t.start) * 1000)
    hl = set(t.highlight)
    accent, primary = extra["accent"], extra["primary"]
    s, e = ass_time(t.start), ass_time(t.end)
    events = []

    def ev(start: float, end: float, tags: str, body: str, layer: int = 2) -> str:
        return f"Dialogue: {layer},{ass_time(start)},{ass_time(end)},{st.name},,0,0,0,,{{{tags}}}{body}"

    def markup(hidden_from: int | None = None) -> str:
        words_by_line = [ln.split(" ") for ln in lines]
        flat_index = 0
        parts = []
        for ws in words_by_line:
            hf = None if hidden_from is None else hidden_from - flat_index
            parts.append(_words_markup(ws, hl, accent, primary, hf if hf is None or hf >= 0 else 0))
            flat_index += len(ws)
        return "\\N".join(parts)

    a = t.anim
    if a in ("typewriter", "words"):
        units = sum(len(ln.split(" ")) for ln in lines) if a == "words" else None
        if a == "words":
            step = min(0.28, max(0.12, (t.end - t.start) * 0.5 / max(units, 1)))
            for k in range(1, units + 1):
                st_t = t.start + (k - 1) * step
                en_t = t.start + k * step if k < units else t.end
                pop = r"\fscx104\fscy104\t(0,90,\fscx100\fscy100)" if k == 1 else ""
                events.append(ev(st_t, en_t, pos_tag + pop + (r"\fad(0,120)" if k == units else ""), markup(k)))
            return events
        # typewriter: reveal characters, keeping the layout fixed by hiding the rest
        full = "\\N".join(lines)
        n = len(full.replace("\\N", ""))
        step = min(0.06, max(0.025, (t.end - t.start) * 0.5 / max(n, 1)))
        shown = 0
        visible = ""
        i = 0
        chars = []
        while i < len(full):
            if full.startswith("\\N", i):
                chars.append("\\N"); i += 2
            else:
                chars.append(full[i]); i += 1
        count = sum(1 for c in chars if c != "\\N")
        for k in range(1, count + 1):
            seen, vis, hid = 0, [], []
            for c in chars:
                if c == "\\N":
                    (vis if seen < k else hid).append(c)
                    continue
                (vis if seen < k else hid).append(clean_text(c))
                seen += 1
            body = "".join(vis) + ("{\\alpha&HFF&}" + "".join(hid) if hid else "")
            st_t = t.start + (k - 1) * step
            en_t = t.start + k * step if k < count else t.end
            events.append(ev(st_t, en_t, pos_tag + (r"\fad(0,150)" if k == count else ""), body))
        return events

    if a == "pop":
        tags = r"\fscx55\fscy55\t(0,110,\fscx108\fscy108)\t(110,190,\fscx100\fscy100)\fad(40,140)"
    elif a == "punch":
        tags = r"\fscx140\fscy140\blur6\t(0,150,\fscx100\fscy100\blur0)\fad(0,120)"
    elif a == "zoom-out":
        tags = rf"\fscx118\fscy118\t(0,{max(dur_ms, 1)},0.6,\fscx100\fscy100)\fad(160,160)"
    elif a == "fade":
        tags = r"\fad(220,220)"
    elif a.startswith("slide-"):
        dx = {"slide-left": 0.07 * W, "slide-right": -0.07 * W}.get(a, 0)
        dy = {"slide-up": 0.035 * H, "slide-down": -0.035 * H}.get(a, 0)
        events.append(ev(t.start, t.end, rf"\an{an}\move({x + dx:.0f},{y + dy:.0f},{x},{y},0,260)\fad(150,150)",
                         markup()))
        return events
    else:
        tags = ""
    events.append(f"Dialogue: 2,{s},{e},{st.name},,0,0,0,,{{{pos_tag}{tags}}}{markup()}")
    return events


# ---- captions -------------------------------------------------------------------------------

def chunk_words(words: list[dict], max_words: int, max_chars: int, max_gap: float = 0.6, max_dur: float = 2.6) -> list[list[dict]]:
    """Group words into short caption chunks that read naturally."""
    chunks: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        if cur:
            gap = w["s"] - cur[-1]["e"]
            chars = sum(len(x["w"]) + 1 for x in cur) + len(w["w"])
            if (len(cur) >= max_words or gap > max_gap or chars > max_chars
                    or w["e"] - cur[0]["s"] > max_dur or cur[-1]["w"].rstrip()[-1:] in ".?!,"
                    or cur[-1].get("brk")):
                chunks.append(cur)
                cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return chunks


def caption_events(words: list[dict], c: Captions, st: Style, W: int, H: int) -> list[str]:
    if c.remove_fillers:
        words = [w for w in words if re.sub(r"[^\w]", "", w["w"].lower()) not in FILLERS]
    words = [dict(w, w=w["w"].strip()) for w in words if w["w"].strip()]
    if not words:
        return []
    max_words = c.max_words if c.style not in ("clean", "minimal") else max(c.max_words, 6)
    max_chars = 22 if c.style in ("bold-pop", "boxed", "neon", "karaoke") else 42
    chunks = chunk_words(words, max_words, max_chars)
    x, y = round(0.5 * W), round(c.y * H)
    pos = rf"\an5\pos({x},{y})"
    hl, base = ass_color(c.highlight), ass_color(c.color)
    events = []
    for ci, ch in enumerate(chunks):
        start = ch[0]["s"]
        end = ch[-1]["e"]
        nxt = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else None
        if nxt is not None and nxt - end < 0.35:
            end = nxt  # no flicker between close chunks
        end = max(end, start + 0.3)
        texts = [(w["w"].upper() if c.uppercase else w["w"]) for w in ch]
        texts = [clean_text(t) for t in texts]
        if c.style == "karaoke":
            parts = []
            for w, tx in zip(ch, texts):
                parts.append(rf"{{\kf{max(int((w['e'] - w['s']) * 100), 1)}}}{tx} ")
            lead = max(int((ch[0]["s"] - start) * 100), 0)
            body = (rf"{{\k{lead}}}" if lead else "") + "".join(parts).rstrip()
            # karaoke fills from SecondaryColour to PrimaryColour
            events.append(f"Dialogue: 1,{ass_time(start)},{ass_time(end)},caption,,0,0,0,,"
                          f"{{{pos}\\1c{hl}\\2c{base}\\fad(60,80)}}{body}")
            continue
        if c.style in ("clean", "minimal"):
            events.append(f"Dialogue: 1,{ass_time(start)},{ass_time(end)},caption,,0,0,0,,{{{pos}\\fad(80,80)}}"
                          + " ".join(texts))
            continue
        # bold-pop / boxed / neon: one event per active word, active word in the highlight colour
        for wi, w in enumerate(ch):
            ws = start if wi == 0 else w["s"]
            we = ch[wi + 1]["s"] if wi + 1 < len(ch) else end
            if we <= ws:
                continue
            body = []
            for k, tx in enumerate(texts):
                if k == wi:
                    body.append(rf"{{\c{hl}}}{tx}{{\c{base}}}")
                else:
                    body.append(tx)
            anim = r"\fscx80\fscy80\t(0,90,\fscx104\fscy104)\t(90,150,\fscx100\fscy100)" if wi == 0 else ""
            glow = r"\blur3" if c.style == "neon" else ""
            events.append(f"Dialogue: 1,{ass_time(ws)},{ass_time(we)},caption,,0,0,0,,{{{pos}{anim}{glow}}}"
                          + " ".join(body))
    return events


AVOID_FACE_STYLES = {"hook", "headline", "subtitle", "kinetic", "big-number", "quote", "chapter", "cta", "label"}


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def place_off_face(t: Title, st: Style, W: int, H: int, faces, fps: int,
                   caption_band: tuple[float, float] | None = None) -> tuple[float, float] | None:
    """If a named-position title would cover a face (or the captions), return a better (x, y); else None.

    The eyes-to-mouth zone is protected hardest, captions are never covered, and hair/forehead
    overlap is acceptable when the frame is tight. Explicit [x, y] positions are the editor's choice."""
    if faces is None or isinstance(t.pos, (list, tuple)) or t.style not in AVOID_FACE_STYLES:
        return None
    a, b = int(t.start * fps), int(t.end * fps) + 1
    win = faces[a:b]
    win = win[np.isfinite(win[:, 1])] if len(win) else win
    if len(win) == 0:
        return None
    core = (float(np.min(win[:, 1] - win[:, 2] * 0.45)), float(np.max(win[:, 1] + win[:, 2] * 0.5)))
    whole = (float(np.min(win[:, 1] - win[:, 2] * 0.8)), float(np.max(win[:, 1] + win[:, 2] * 0.85)))
    U = type_unit(W, H)
    n_lines = max(t.text.count("\n") + 1, len(t.text) // 18 + 1)
    half = n_lines * st.size * U * 0.62 / H
    x, y0 = POSITIONS.get(t.pos, POSITIONS["center"])

    def cost(y: float) -> float:
        lo, hi = y - half, y + half
        c = _overlap(lo, hi, *core) * 20 + _overlap(lo, hi, *whole) * 2
        if caption_band:
            c += _overlap(lo, hi, *caption_band) * 50
        if lo < 0.07 or hi > 0.9:
            c += 100
        return c + abs(y - y0) * 0.05  # prefer staying near the requested spot

    if cost(y0) < 1e-3:
        return None
    cands = [y0, 0.12, 0.16, 0.22, whole[1] + half + 0.015, core[1] + half + 0.01, 0.80, 0.86]
    best = min(cands, key=cost)
    return None if abs(best - y0) < 1e-3 else (x, best)


def build_ass(plan: Plan, W: int, H: int, caption_words: list[dict] | None, faces=None, log=print) -> str:
    styles: list[Style] = []
    events: list[str] = []
    caption_band = None
    if plan.captions and caption_words:
        ch = plan.captions.size * type_unit(W, H) * 1.35 / H  # up to two lines
        caption_band = (plan.captions.y - ch, plan.captions.y + ch)
    for t in plan.titles:
        st, extra = title_style(t, plan.brand)
        moved = place_off_face(t, st, W, H, faces, plan.fps, caption_band)
        if moved:
            log(f"  moved title {t.text[:24]!r} to y={moved[1]:.2f} so it doesn't cover a face")
            t = Title(**{**t.__dict__, "pos": [moved[0], moved[1]]})
        styles.append(st)
        events += title_events(t, st, extra, W, H)
    if plan.captions and caption_words:
        cst = caption_style(plan.captions)
        styles.append(cst)
        events += caption_events(caption_words, plan.captions, cst, W, H)
    header = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0",
        "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
    ]
    header += [f"Style: {s.line(H, W)}" for s in styles]
    header += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    return "\n".join(header + events) + "\n"
