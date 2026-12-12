"""One-command app / product promo reel from a short brief.

    studio promo projects/x/brief.promo.json

Builds the professional structure from docs/craft/motion.md, four bars of music:
  bar 1  hook: the owner on camera (slow push, vignette) or big kinetic type, the problem as text on frame 0,
         ending in a zoom-blur punch into the drop
  bar 2  drop: a 3D phone flies in with feature 1, swaps to feature 2 on the half bar
  bar 3  three phones fan in in 3D with feature 3, then fly out
  bar 4  outro line on camera (zoom-blur landing), then the logo end card

It writes scenes/*.json (edit them and re-run with --skip-build to fine-tune), an original music bed cut to
the bars, a sound-design pass, plan.json, renders, and runs the director's review.

Brief (paths relative to the brief):
{
  "name": "CloudWink", "icon": "raw/icon.png", "tagline": "Every photo. One private place.",
  "brand": {"primary": "#FF4C00", "bg": "#F4F5FC", "glows": ["#FF6A32", "#60B3D0", "#FFC2A7"], "ink": "#14151A"},
  "hook": {"lines": ["Where do all", "my photos", "actually live?"], "accent": ["live?"]},
  "selfie": {"file": "raw/me.mov", "speed": 0.5, "hook_in": 0.0, "outro_in": 3.75, "grade": "film"},
  "style": "studio",   # optional: cut the person out onto a white studio backdrop, giant word behind them
                       # (hook.behind / outro.behind set the words; default: last hook word / app name)
  "features": [
    {"screen": "raw/screens/01.png", "lines": ["Every photo.", "One private place."], "accent": ["private"]},
    {"screen": "raw/screens/02.png", "lines": ["Albums for", "every story."], "accent": ["story."], "taps": [[0.5, 0.4]]},
    {"screen": "raw/screens/03.png", "lines": ["Share a link.", "Set the rules."], "accent": ["rules."]}
  ],
  "extra_screens": ["raw/screens/04.png", "raw/screens/05.png"],
  "outro": {"lines": ["so I'm", "building it."], "accent": ["building"]},
  "music": {"mood": "lofi", "bpm": 96}
}
A feature "screen" can be a long screenshot (add "scroll": true) or a screen recording (.mp4/.mov).
"""
from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .media import ROOT, StudioError, probe


def _bg(brand: dict) -> dict:
    g = brand.get("glows", ["#FF6A32", "#60B3D0", "#FFC2A7"])
    glows = [[g[0], 0.05, 0.05, 0.7]]
    if len(g) > 1:
        glows.append([g[1], 0.95, 0.95, 0.7])
    if len(g) > 2:
        glows.append([g[2], 0.9, 0.2, 0.4])
    return {"type": "glow", "base": brand.get("bg", "#F4F5FC"), "strength": 0.7, "glows": glows}


def _screen(f: dict, at: float, rel) -> dict:
    sp = {"file": rel(f["screen"]), "at": at}
    if f.get("scroll"):
        sp["scroll"] = [[at + 0.5, 0.0], [at + 1.6, 1.0]]
    return sp


def build(brief_path: Path) -> dict:
    """Write scenes, music and plan for a brief. Returns paths and timings."""
    brief_path = Path(brief_path).resolve()
    proj = brief_path.parent
    b = json.loads(brief_path.read_text())
    feats = b.get("features", [])
    if len(feats) < 2:
        raise StudioError("A promo needs at least 2 features (screens + a short line each).")
    brand = b.get("brand", {})
    primary, ink = brand.get("primary", "#FF4C00"), brand.get("ink", "#14151A")
    bpm = float(b.get("music", {}).get("bpm", 96))
    bar = 240.0 / bpm
    half = bar / 2
    (proj / "scenes").mkdir(exist_ok=True)
    (proj / "out").mkdir(exist_ok=True)

    def rel(p: str) -> str:          # brief-relative path -> scene-relative path
        return str(Path("..") / p)

    bg = _bg(brand)
    scenes: dict[str, dict] = {}
    selfie = b.get("selfie")
    base_plan = None
    if selfie:
        info = probe(proj / selfie["file"])
        speed = float(selfie.get("speed", 1.0))
        base_plan = {"format": "reel", "fps": 30, "sources": {"me": selfie["file"]}, "grade": selfie.get("grade", "film"),
                     "timeline": [{"src": "me", "in": 0, "out": round(info.duration - 0.05, 3), "speed": speed,
                                   "fit": "track", "mute": True}], "output": "out/selfie_base.mp4"}
        (proj / "selfie_base.json").write_text(json.dumps(base_plan, indent=1))
        hook_in = float(selfie.get("hook_in", 0)) / speed
        outro_in = float(selfie.get("outro_in", info.duration * 0.7)) / speed

    hook = b["hook"]
    hook_text = {"type": "text", "lines": hook["lines"], "accent": hook.get("accent", []), "at": -0.3, "stagger": 0.09,
                 "out": bar - 0.4}
    studio = b.get("style") == "studio"

    def behind(word: str, y: float, at: float = 0.0) -> dict:
        """A giant word that sits behind the cut-out person, sized to span ~88% of the width."""
        size = min(0.2, 0.88 * 1080 / (max(len(word), 1) * 0.68) / (0.56 * 1920))
        return {"type": "text", "lines": [word], "at": at, "stagger": 0, "y": y, "size": round(size, 4),
                "color": primary, "weight": 800}

    def cutout(t_in: float, dur: float, land: bool) -> dict:
        # medium shot: smaller than the frame and low, so the word behind shows above and around the head
        # x/y name the source point placed at the frame centre: y 0.39 at 0.9x puts the head top near 18% of the
        # frame and runs the body off the bottom, leaving clear backdrop above for the word.
        keys = ([{"t": 0, "scale": 1.05, "y": 0.39}, {"t": 0.35, "scale": 0.9, "y": 0.39, "ease": "expo"}] if land else
                [{"t": 0, "scale": 0.9, "y": 0.39}])
        keys.append({"t": dur, "scale": 0.93, "y": 0.39, "ease": "linear"})
        return {"type": "video", "file": "../out/selfie_base.mp4", "in": t_in, "matte": True, "shadow": 0.28,
                "keys": keys}

    if selfie and studio:
        scenes["a_hook"] = {"size": [1080, 1920], "fps": 30, "dur": bar, "bg": {"type": "studio"}, "layers": [
            behind(hook.get("behind", hook["lines"][-1].upper().strip("?.!")), 0.135),
            cutout(hook_in, bar, False),
            dict(hook_text, y=0.83, size=0.07, color=ink, accent_color=primary),
            {"type": "flash", "at": [bar - 0.06], "dur": 0.22, "strength": 0.9}]}
    elif selfie:
        scenes["a_hook"] = {"size": [1080, 1920], "fps": 30, "dur": bar, "grain": 0, "layers": [
            {"type": "video", "file": "../out/selfie_base.mp4", "in": hook_in, "vignette": 0.55,
             "keys": [{"t": 0, "scale": 1.0}, {"t": bar - 0.35, "scale": 1.1, "ease": "inout"},
                      {"t": bar, "scale": 1.7, "zoomblur": 0.35, "ease": "in"}]},
            dict(hook_text, y=0.73, size=0.075, color="#FFFFFF", box=ink)]}
    else:
        scenes["a_hook"] = {"size": [1080, 1920], "fps": 30, "dur": bar, "bg": bg, "layers": [
            dict(hook_text, y=0.42, size=0.12, color=ink, accent_color=primary),
            {"type": "phone", "width": 0.5, "screens": [_screen(feats[0], 0, rel)],
             "keys": [{"t": 0, "y": 1.6, "pitch": 30}, {"t": bar - 0.5, "y": 1.6, "pitch": 30},
                      {"t": bar, "y": 1.15, "pitch": 20, "ease": "in"}]},
            {"type": "flash", "style": "leak", "at": [bar - 0.15], "dur": 0.35, "color": brand.get("glows", ["#FF8A3D"])[0]}]}

    f1, f2 = feats[0], feats[1]
    scenes["b_phone"] = {"size": [1080, 1920], "fps": 30, "dur": bar, "bg": bg, "layers": [
        {"type": "phone", "width": 0.5, "screens": [_screen(f1, 0, rel), _screen(f2, half, rel)],
         "taps": [[half + 0.35, t[0], t[1]] for t in f2.get("taps", [])] +
                 [[0.85, t[0], t[1]] for t in f1.get("taps", [])],
         "shake": [[0.62, 1.0]],
         "keys": [{"t": 0, "x": 0.5, "y": 1.45, "z": 0.3, "yaw": -30, "pitch": 45, "roll": 12},
                  {"t": 0.7, "x": 0.5, "y": 0.63, "z": 0, "yaw": -14, "pitch": 8, "roll": -2, "ease": "expo"},
                  {"t": bar, "x": 0.5, "y": 0.61, "z": -0.05, "yaw": 12, "pitch": 4, "roll": 1, "ease": "inout"}]},
        {"type": "text", "lines": f1["lines"], "accent": f1.get("accent", []), "at": 0.12, "out": half - 0.1,
         "y": 0.135, "size": 0.085, "color": ink, "accent_color": primary},
        {"type": "text", "lines": f2["lines"], "accent": f2.get("accent", []), "at": half + 0.05,
         "y": 0.135, "size": 0.085, "color": ink, "accent_color": primary}]}

    f3 = feats[2] if len(feats) > 2 else feats[0]
    pool = [x.get("screen") for x in feats[3:]] + b.get("extra_screens", []) + [feats[0]["screen"], feats[1]["screen"]]
    left, right = pool[0], pool[1]
    scenes["c_fan"] = {"size": [1080, 1920], "fps": 30, "dur": bar, "bg": bg, "layers": [
        {"type": "phone", "width": 0.42, "screens": [[rel(left), 0]],
         "keys": [{"t": 0, "x": -0.4, "y": 0.66, "z": 0.3, "yaw": 40, "roll": -8},
                  {"t": 0.75, "x": 0.22, "y": 0.64, "z": 0.22, "yaw": 22, "roll": -6, "ease": "expo"},
                  {"t": bar - 0.5, "x": 0.2, "y": 0.63, "z": 0.2, "yaw": 18, "roll": -6, "ease": "inout"},
                  {"t": bar, "x": 0.2, "y": -0.6, "z": 0.2, "yaw": 18, "roll": -6, "ease": "in"}]},
        {"type": "phone", "width": 0.42, "screens": [[rel(right), 0]],
         "keys": [{"t": 0, "x": 1.4, "y": 0.66, "z": 0.3, "yaw": -40, "roll": 8},
                  {"t": 0.15, "x": 1.4, "y": 0.66, "z": 0.3, "yaw": -40, "roll": 8},
                  {"t": 0.9, "x": 0.78, "y": 0.64, "z": 0.22, "yaw": -22, "roll": 6, "ease": "expo"},
                  {"t": bar - 0.45, "x": 0.8, "y": 0.63, "z": 0.2, "yaw": -18, "roll": 6, "ease": "inout"},
                  {"t": bar, "x": 0.8, "y": -0.6, "z": 0.2, "yaw": -18, "roll": 6, "ease": "in"}]},
        {"type": "phone", "width": 0.48, "screens": [_screen(f3, 0, rel)],
         "taps": [[1.3, t[0], t[1]] for t in f3.get("taps", [])],
         "keys": [{"t": 0, "x": 0.5, "y": 1.5, "pitch": 40}, {"t": 0.3, "x": 0.5, "y": 1.5, "pitch": 40},
                  {"t": 1.0, "x": 0.5, "y": 0.62, "pitch": 4, "yaw": -4, "ease": "expo"},
                  {"t": bar - 0.4, "x": 0.5, "y": 0.61, "pitch": 2, "yaw": 4, "scale": 1.05, "ease": "inout"},
                  {"t": bar, "x": 0.5, "y": -0.6, "pitch": 2, "yaw": 4, "scale": 1.05, "ease": "in"}]},
        {"type": "text", "lines": f3["lines"], "accent": f3.get("accent", []), "at": 0.1, "out": bar - 0.45,
         "y": 0.135, "size": 0.085, "color": ink, "accent_color": primary}]}

    outro = b.get("outro")
    if outro:
        layers = [{"type": "text", "lines": outro["lines"], "accent": outro.get("accent", []), "at": 0.12,
                   "stagger": 0.1, "size": 0.085, "accent_color": primary}]
        if selfie and studio:
            scenes["d_outro"] = {"size": [1080, 1920], "fps": 30, "dur": half, "bg": {"type": "studio"}, "layers": [
                behind(outro.get("behind", b["name"].upper()), 0.135),
                cutout(outro_in, half, True),
                dict(layers[0], y=0.83, size=0.075, color=ink)]}
        elif selfie:
            scenes["d_outro"] = {"size": [1080, 1920], "fps": 30, "dur": half, "grain": 0, "layers": [
                {"type": "video", "file": "../out/selfie_base.mp4", "in": outro_in,
                 "keys": [{"t": 0, "scale": 1.45, "zoomblur": 0.3}, {"t": 0.3, "scale": 1.0, "zoomblur": 0, "ease": "expo"}]},
                dict(layers[0], y=0.73, color="#FFFFFF", box=ink)]}
        else:
            scenes["d_outro"] = {"size": [1080, 1920], "fps": 30, "dur": half, "bg": bg,
                                 "layers": [dict(layers[0], y=0.45, size=0.11, color=ink)]}
    end_dur = half if outro else bar
    scenes["e_end"] = {"size": [1080, 1920], "fps": 30, "dur": end_dur, "bg": bg, "fade_out": 0.3, "layers": [
        {"type": "image", "file": rel(b["icon"]), "width": 0.3, "shadow": 0.22,
         "keys": [{"t": 0, "y": 0.42, "scale": 0.01, "roll": -25}, {"t": 0.45, "y": 0.42, "scale": 1.0, "roll": 0, "ease": "back"},
                  {"t": end_dur, "y": 0.415, "scale": 1.05, "ease": "linear"}]},
        {"type": "text", "lines": [b["name"]], "at": 0.22, "y": 0.57, "size": 0.13, "color": ink},
        {"type": "text", "lines": [b.get("tagline", "")], "accent": b.get("tagline_accent", []), "at": 0.45, "y": 0.635,
         "size": 0.042, "weight": 600, "color": "#5A5E6E", "accent_color": primary, "anim": "fade"}]}

    for name, sc in scenes.items():
        (proj / "scenes" / f"{name}.json").write_text(json.dumps(sc, indent=1))

    # Timeline + sound design, all on the bar grid.
    order = list(scenes)
    durs = [scenes[n]["dur"] for n in order]
    total = sum(durs)
    t = 0.0
    starts = {}
    for n, d in zip(order, durs):
        starts[n] = t
        t += d
    music = b.get("music", {})
    sources = {n: f"out/{n}.mp4" for n in order}
    if music.get("file"):
        sources["music"] = music["file"]
    else:
        sources["music"] = "out/music.wav"
    B, C = starts["b_phone"], starts["c_fan"]
    sfx = [{"name": "swoosh", "at": 0.0, "gain_db": -16}, {"name": "riser", "at": max(B - 2.0, 0.2), "gain_db": -12},
           {"name": "whoosh", "at": B - 0.4, "gain_db": -9}, {"name": "impact", "at": B, "gain_db": -8},
           {"name": "swoosh", "at": B + 0.12, "gain_db": -16}, {"name": "swipe", "at": B + half, "gain_db": -10},
           {"name": "whoosh", "at": C - 0.05, "gain_db": -11}, {"name": "swoosh", "at": C + 0.15, "gain_db": -14},
           {"name": "swoosh", "at": C + 0.3, "gain_db": -14}, {"name": "whoosh", "at": C + bar - 0.45, "gain_db": -10}]
    taps = [(B + half + 0.35, f2.get("taps")), (B + 0.85, f1.get("taps")), (C + 1.3, f3.get("taps"))]
    sfx += [{"name": "tap", "at": round(at, 3), "gain_db": -12} for at, tp in taps if tp]
    if "d_outro" in starts:
        sfx += [{"name": "hit", "at": starts["d_outro"], "gain_db": -10}]
    E = starts["e_end"]
    sfx += [{"name": "whoosh", "at": E - 0.15, "gain_db": -14}, {"name": "bubble", "at": E + 0.05, "gain_db": -12},
            {"name": "ding", "at": E + 0.3, "gain_db": -14}]
    plan = {"format": "reel", "fps": 30, "grade": "none", "sources": sources,
            "timeline": [{"src": n, "in": 0, "out": round(scenes[n]["dur"], 4), "fit": "cover", "mute": True} for n in order],
            "music": {"file": "music", "gain_db": music.get("gain_db", -6), "duck": False, "fade_out": 0.6},
            "sfx": sfx, "output": "out/final.mp4"}
    (proj / "plan.json").write_text(json.dumps(plan, indent=1))
    return {"project": str(proj), "scenes": order, "bar": bar, "duration": total, "base_plan": base_plan is not None,
            "music": None if music.get("file") else {"dur": total, "mood": music.get("mood", "lofi"), "bpm": bpm,
                                                     "drop": B}}


def run_promo(brief_path: Path, skip_build: bool = False, log=print) -> dict:
    brief_path = Path(brief_path).resolve()
    proj = brief_path.parent
    if skip_build:
        plan = json.loads((proj / "plan.json").read_text())
        info = {"scenes": [s["src"] for s in plan["timeline"]], "base_plan": (proj / "selfie_base.json").exists(),
                "music": None}
    else:
        info = build(brief_path)
    sh = str(ROOT / "studio.sh")

    def sh_run(*args):
        r = subprocess.run([sh, *map(str, args)], capture_output=True, text=True)
        if r.returncode != 0:
            raise StudioError(f"studio {' '.join(map(str, args))} failed:\n{r.stderr[-1500:]}")
        return r.stdout

    if info["base_plan"]:
        log("rendering the on-camera base (graded)...")
        sh_run("render", proj / "selfie_base.json")
    if info.get("music"):
        m = info["music"]
        sh_run("music", proj / "out" / "music.wav", "--dur", m["dur"], "--mood", m["mood"], "--bpm", m["bpm"],
               "--drop", m["drop"])
    log(f"rendering {len(info['scenes'])} motion scenes...")
    with ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(lambda n: sh_run("motion", proj / "scenes" / f"{n}.json", proj / "out" / f"{n}.mp4"),
                    info["scenes"]))
    log("assembling, sound design, mastering...")
    sh_run("render", proj / "plan.json")
    from .review import review
    r = review(proj / "out" / "final.mp4", proj / "plan.json")
    log(f"director's review: {r['score']}/100 {'PASS' if r['pass'] else 'NOT READY'}"
        + (f" (blocked: {', '.join(r['blockers'])})" if r["blockers"] else ""))
    for f in r["fixes"]:
        log(f"  - {f}")
    return {"video": str(proj / "out" / "final.mp4"), "review": r}
