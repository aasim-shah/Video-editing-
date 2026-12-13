"""Director's review: score a render against what professional short-form editors do.

    studio review out/final.mp4 --plan plan.json

Measures the video itself (no guessing from the plan where the picture can tell):
  hook       the first second moves and, if the plan says so, shows text by 0.3 s
  motion     the longest stretch where the picture barely changes (pros: never over ~1.5 s)
  pacing     average shot length (cuts are detected from the frames, or taken from the plan)
  rhythm     share of cuts within 70 ms of a music beat (beats from the plan's music)
  sound      share of cuts with an audio hit (whoosh, impact, beat) within 120 ms
  loudness   -14 LUFS +/-1, true peak <= -1 dBTP
  ending     a fade, an end card hold, or a hard out on a beat; not a mid-motion stop

Prints a score out of 100, what passed, and concrete fixes. Deliverable: 85+ and no blocker
(a failed design check: hook text, type, product presentation, sound on cuts, a soundtrack).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .media import probe, run


def _frames(path: Path, fps: float = 10, w: int = 90, h: int = 160) -> np.ndarray:
    raw = run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vf",
               f"fps={fps},scale={w}:{h},format=gray", "-f", "rawvideo", "-"]).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)


def _audio(path: Path, sr: int = 22050) -> np.ndarray:
    raw = run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1",
               "-ar", str(sr), "-f", "f32le", "-"]).stdout
    return np.frombuffer(raw, np.float32)


def _onset_env(x: np.ndarray, sr: int = 22050, hop: int = 256) -> tuple[np.ndarray, float]:
    n_fft = 1024
    if len(x) < n_fft:
        return np.zeros(1), hop / sr
    frames = np.lib.stride_tricks.sliding_window_view(x, n_fft)[::hop] * np.hanning(n_fft)
    mag = np.log1p(np.abs(np.fft.rfft(frames, axis=1)) * 10)
    flux = np.maximum(np.diff(mag, axis=0), 0).sum(1)
    return np.concatenate([[0], flux]), hop / sr


def _scene_meta(plan) -> list[dict]:
    out = []
    for s in plan.segments:
        side = Path(str(s.path) + ".scene.json")
        if side.exists():
            out.append(json.loads(side.read_text()))
    return out


def _plan_texts(plan) -> list[dict]:
    """Every piece of on-screen text on the output timeline: plan titles, captions, motion-scene text."""
    from .titles import title_style
    texts = []
    brand = plan.brand
    for t in plan.titles:
        st, _ = title_style(t, brand)
        lines = t.text.split("\n")
        texts.append({"t": t.start, "text": t.text, "px": float(t.size or st.size),
                      "weight": 800 if (st.bold and "Playfair" not in st.font) else 400,
                      "max_words": max(len(l.split()) for l in lines) if len(lines) > 1 else min(len(t.text.split()), 6) +
                      (0 if len(t.text.split()) <= 4 else 2)})
    if plan.captions:
        texts.append({"t": 0.0, "text": "(captions)", "px": plan.captions.size, "weight": 800,
                      "max_words": plan.captions.max_words})
    starts = plan.segment_starts()
    for s, st in zip(plan.segments, starts):
        side = Path(str(s.path) + ".scene.json")
        if not side.exists():
            continue
        for x in json.loads(side.read_text())["text"]:
            at = st + max(0.0, (x["at"] - s.src_in) / s.speed)
            if at < st + s.duration:
                texts.append({"t": at, "text": " / ".join(x["lines"]), "px": x["font_px_frac"],
                              "weight": x["weight"], "max_words": max(len(l.split()) for l in x["lines"])})
    return texts


def _aspect_off(path, W: int, H: int) -> bool:
    try:
        i = probe(path)
        return abs(i.width / max(i.height, 1) - W / H) > 0.08
    except Exception:
        return False


def detect_cuts(frames: np.ndarray, fps: float) -> tuple[list[float], np.ndarray]:
    """Hard cuts from frame differences: a spike well above the local motion level."""
    d = np.abs(np.diff(frames, axis=0)).mean((1, 2))
    cuts = []
    for i, v in enumerate(d):
        lo, hi = max(0, i - 5), min(len(d), i + 6)
        local = np.median(np.r_[d[lo:i], d[i + 1:hi]]) if hi - lo > 1 else 0
        if v > 18 and v > 3.5 * (local + 1):
            t = (i + 1) / fps
            if not cuts or t - cuts[-1] > 0.25:
                cuts.append(t)
    return cuts, d


def review(video: str | Path, plan_path: str | Path | None = None) -> dict:
    video = Path(video)
    info = probe(video)
    dur = info.duration
    fps = 10.0
    fr = _frames(video, fps)
    cuts, diff = detect_cuts(fr, fps)
    plan = None
    beats: list[float] = []
    if plan_path:
        from .plan import load_plan
        plan = load_plan(Path(plan_path))
        seg_t = plan.segment_starts()
        starts = seg_t[1:]
        # A planned hard punch-in (no ramp, 5%+ zoom) is a jump cut on screen, even when the frame difference is
        # too small to detect (pale backgrounds, small zooms). Count it as a cut and a designed moment.
        punch_cuts = []
        for t0, sg in zip(seg_t, plan.segments):
            for pu in getattr(sg, "punches", []) or []:
                at = t0 + (pu.start - sg.src_in) / (sg.speed or 1.0)
                if pu.ease == 0 and pu.scale >= 1.05 and 0.3 < at - t0 < sg.duration - 0.3:
                    punch_cuts.append(round(at, 3))
        starts = sorted(starts + punch_cuts)
        if starts:
            cuts = sorted(set(round(s, 3) for s in starts) | set(c for c in cuts
                                                                  if all(abs(c - s) > 0.3 for s in starts)))
        if plan.music:
            side = Path(plan.music.path).with_suffix(".json")
            if side.exists():
                beats = [b + plan.music.start - plan.music.src_in for b in json.loads(side.read_text())["beats"]]
            else:
                from .analyze import beats as find_beats
                beats = [b + plan.music.start - plan.music.src_in for b in find_beats(plan.music.path)["beats"]]
    checks: list[dict] = []

    def check(name, weight, score, detail, fix=None, critical=False):
        """critical: a design failure no amount of good timing makes up for (blocks delivery below 0.7)."""
        checks.append({"check": name, "weight": weight, "score": round(float(np.clip(score, 0, 1)), 2),
                       "detail": detail, "fix": fix if score < 0.999 else None, "critical": critical})

    # --- hook: movement in the first second, text early
    first = diff[: int(fps)] if len(diff) else np.zeros(1)
    moving = float(np.mean(first > 1.5)) if len(first) else 0
    early_cut = any(c <= 1.0 for c in cuts)
    check("hook: first second moves", 10, 1.0 if (moving > 0.6 or early_cut) else moving / 0.6,
          f"{moving:.0%} of the first second is in motion",
          "Open on movement: a push-in, a punch, a fly-in or a cut inside the first second.")
    if plan is not None:
        texts = _plan_texts(plan)
        t0 = min([x["t"] for x in texts] + [99])
        check("hook: text on screen by 0.3 s", 15, 1.0 if t0 <= 0.3 else (0.6 if t0 <= 1.0 else 0.0),
              f"first text at {t0:.2f} s" if t0 < 99 else "no text anywhere",
              "Put the hook as text on frame 0 so it lands with the sound off.", critical=True)
        if texts:
            hook = min(texts, key=lambda x: x["t"])
            bold = hook["weight"] >= 700
            big = hook["px"] >= 0.035
            short = hook["max_words"] <= 4
            check("type: hook is big, bold, short lines", 15, 0.4 * bold + 0.3 * big + 0.3 * short,
                  f"hook '{hook['text'][:32]}': weight {hook['weight']}, {hook['px']:.3f} H, "
                  f"{hook['max_words']} words/line",
                  "Hook type: heavy weight (700+), >= 3.5% of frame height, 2-4 words per line, one accent word.",
                  critical=True)
        flat = [s for s in plan.segments if s.kind == "image" and s.fit in ("blur", "contain")
                and _aspect_off(s.path, plan.width, plan.height)]
        metas = _scene_meta(plan)
        phones = sum(m.get("phones", 0) + m.get("windows", 0) for m in metas)
        if flat or phones:
            check("product: screens shown in a device", 10, 0.0 if flat else 1.0,
                  f"{len(flat)} flat screenshot shot(s)" if flat else f"{phones} 3D device/window shot(s)",
                  "Present app screens in a 3D phone (`studio motion`, docs/craft/motion.md), not as flat images.",
                  critical=True)

        cut = [(Path(m["scene"]).stem, c) for m in metas for c in m.get("cut_off", [])]
        if metas:
            check("framing: nothing cut off by the frame edge", 8, 0.0 if cut else 1.0,
                  "; ".join(f"{sc}: {c['layer']} {c['share']:.0%} past the {c['edge']} edge at {c['t']} s"
                            for sc, c in cut[:4]) if cut else "every device, window and card rests inside the frame",
                  "Keep resting devices, windows and cards inside the frame with a margin; only colour wipes and "
                  "deliberate peeks bleed (mark them \"bleed\": true).", critical=True)

    # --- motion: longest near-static stretch, ignoring a final hold of <= 1.2 s (end card)
    static = diff < 1.0
    longest, run_len, worst_at = 0, 0, 0.0
    tail = int(1.2 * fps)
    for i, s in enumerate(static[: max(len(static) - tail, 0)]):
        run_len = run_len + 1 if s else 0
        if run_len > longest:
            longest, worst_at = run_len, (i - run_len + 2) / fps
    lsec = longest / fps
    check("motion: nothing static over 1.5 s", 15, 1.0 if lsec <= 1.5 else max(0, 1 - (lsec - 1.5) / 2.5),
          f"longest still stretch {lsec:.1f} s" + (f" from {worst_at:.1f} s" if lsec > 1.5 else ""),
          f"Add a push, drift, punch-in or cut around {worst_at:.1f} s.")

    # --- big designed moments (fly-ins, punches, whips, cuts), grain and handheld jitter filtered out
    import cv2
    blurred = np.stack([cv2.GaussianBlur(f, (0, 0), 2.5) for f in fr]) if len(fr) else fr
    bd = np.abs(np.diff(blurred, axis=0)).mean((1, 2)) if len(fr) > 1 else np.zeros(1)
    events = []
    for i, v in enumerate(bd):
        if v > 20 and (not events or i - events[-1] >= 4):
            events.append(i)
    if plan is not None:
        for pc in punch_cuts:
            i = int(round(pc * fps)) - 1
            if all(abs(i - e) >= 4 for e in events):
                events.append(i)
        events.sort()
    bars = max(dur / 2.5, 1)
    per_bar = len(events) / bars
    check("energy: a big move every bar", 10, min(per_bar, 1.0),
          f"{len(events)} big moves in {dur:.1f} s ({per_bar:.1f} per 2.5 s)",
          "Give every 2.5 s a designed moment: fly-in, punch-in, whip, speed ramp or a hard cut on the beat.")

    # --- pacing
    bounds = [0.0] + [c for c in cuts if 0 < c < dur] + [dur]
    shots = np.diff(bounds)
    avg = float(np.mean(shots)) if len(shots) else dur
    longest_shot = float(np.max(shots)) if len(shots) else dur
    check("pacing: average shot <= 2.5 s", 10, 1.0 if avg <= 2.5 else max(0, 1 - (avg - 2.5) / 3),
          f"{len(shots)} shots, average {avg:.1f} s, longest {longest_shot:.1f} s",
          "Cut tighter or split long shots with punch-ins/b-roll.")

    # --- rhythm
    if beats and cuts:
        b = np.array(beats)
        offs = [float(np.min(np.abs(b - c))) for c in cuts]
        on = float(np.mean(np.array(offs) <= 0.07))
        check("rhythm: cuts on the beat", 15, on / 0.7, f"{on:.0%} of {len(cuts)} cuts within 70 ms of a beat",
              "Snap segment boundaries to beat times (`studio music` / `studio beats`).")

    # --- sound on cuts
    sound_score = None
    if info.has_audio and cuts:
        x = _audio(video)
        env, hop_s = _onset_env(x)
        med = float(np.median(env)) + 1e-6
        hits = 0
        for c in cuts:
            i0, i1 = int((c - 0.12) / hop_s), int((c + 0.12) / hop_s) + 1
            seg = env[max(i0, 0):max(i1, 1)]
            if len(seg) and seg.max() > 2.5 * med:
                hits += 1
        sound_score = hits / len(cuts)
        check("sound: every change has a hit", 15, sound_score / 0.8,
              f"{hits}/{len(cuts)} cuts have an audio accent",
              "Add a whoosh/swipe/impact (or cut on a drum hit) at each visual change.", critical=True)

    # --- loudness
    from .qc import report as qc_report
    q = qc_report(video)
    a = q.get("audio") or {}
    lufs, tp = a.get("integrated_lufs"), a.get("true_peak_dbfs")
    if lufs is None or lufs <= -60:
        check("loudness: -14 LUFS", 10, 0.3, "silent soundtrack", "Add music or sound design; silent reels lose viewers.",
              critical=True)
    else:
        ok = abs(lufs + 14) <= 1 and (tp is None or tp <= -0.9)
        check("loudness: -14 LUFS", 10, 1.0 if ok else 0.5, f"{lufs} LUFS, peak {tp} dBTP",
              "Re-render: the engine masters to -14 LUFS / -1 dBTP.")

    # --- ending
    lum = fr.mean((1, 2))
    end_fade = len(lum) > 8 and lum[-1] < 0.75 * lum[-8:-4].mean()
    end_hold = len(diff) > 8 and np.mean(diff[-8:] < 2.0) > 0.7
    end_on_beat = bool(beats) and min(abs(np.array(beats) - dur)) < 0.08
    check("ending: clean out", 5, 1.0 if (end_fade or end_hold or end_on_beat) else 0.4,
          "fade" if end_fade else ("held end card" if end_hold else ("hard out on a beat" if end_on_beat else "stops mid-motion")),
          "End on a fade, a held logo/end card (~1 s) or a hard cut on the downbeat.")

    total_w = sum(c["weight"] for c in checks)
    score = round(100 * sum(c["weight"] * c["score"] for c in checks) / total_w)
    blockers = [c["check"] for c in checks if c["critical"] and c["score"] < 0.7]
    return {"video": str(video), "duration": round(dur, 2), "score": score, "pass": score >= 85 and not blockers,
            "blockers": blockers,
            "cuts": [round(c, 2) for c in cuts], "checks": checks,
            "fixes": [c["fix"] for c in sorted(checks, key=lambda c: c["score"] * c["weight"]) if c["fix"]],
            "manual": ["Watch it once with sound and once muted: does the story land in both?",
                       "Text: inside safe zones (top 14%, bottom 20% clear), never on the face, readable in 1 s.",
                       "Colour: skin natural, brand colours consistent, no shot noticeably off from the rest."]}
