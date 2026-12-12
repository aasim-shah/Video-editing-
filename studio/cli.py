"""Command line: `python -m studio <command>` (or `./studio <command>`). Run with -h for help."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .media import ROOT, StudioError, probe


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def cmd_probe(a):
    _print(probe(a.file).to_dict())


def cmd_transcribe(a):
    from .transcribe import to_srt, transcribe
    cache = Path(a.cache) if a.cache else Path(a.file).resolve().parent / "work" / "cache"
    tr = transcribe(a.file, a.model, a.language, cache, log=lambda m: print(m, file=sys.stderr))
    out = Path(a.out) if a.out else Path(a.file).with_suffix(".words.json")
    out.write_text(json.dumps(tr, indent=1, ensure_ascii=False))
    out.with_suffix("").with_suffix(".srt").write_text(to_srt(tr["words"]))
    print(f"# {tr['language']}  ->  {out}")
    for s in tr["segments"]:
        print(f"[{s['s']:7.2f} - {s['e']:7.2f}] {s['text']}")


def cmd_autocut(a):
    from .analyze import autocut
    words = None
    if a.words:
        words = json.loads(Path(a.words).read_text())["words"]
    elif not a.no_transcript:
        from .transcribe import transcribe
        cache = Path(a.file).resolve().parent / "work" / "cache"
        try:
            words = transcribe(a.file, a.model, None, cache, log=lambda m: print(m, file=sys.stderr))["words"]
        except StudioError as e:
            print(f"(no transcript: {e}; using silence detection)", file=sys.stderr)
    r = autocut(a.file, words, max_pause=a.max_pause, remove_fillers=not a.keep_fillers)
    if a.src:
        r["timeline"] = [{"src": a.src, "in": k["in"], "out": k["out"]} for k in r["keep"]]
    _print(r)


def cmd_silences(a):
    from .analyze import silences
    _print([{"start": round(s, 3), "end": round(e, 3)} for s, e in silences(a.file, a.noise, a.min)])


def cmd_scenes(a):
    from .analyze import scenes
    _print(scenes(a.file, a.threshold))


def cmd_beats(a):
    from .analyze import beats
    r = beats(a.file)
    if not a.all:
        r["beats"] = r["beats"][:64]
    _print(r)


def cmd_faces(a):
    from .faces import detect_track
    info = probe(a.file)
    end = a.end if a.end else info.duration
    tr = detect_track(Path(a.file), a.start, end, int((end - a.start) * 4) or 1)
    print(json.dumps({"found": tr.found, "samples_per_second": 4,
                      "cx": tr.cx.round(3).tolist(), "cy": tr.cy.round(3).tolist(),
                      "face_height": tr.size.round(3).tolist()}))


def cmd_sfx(a):
    from .sfx import DESCRIPTIONS, generate_all, sfx_path
    if a.name:
        print(sfx_path(a.name))
        return
    generate_all()
    for n, d in DESCRIPTIONS.items():
        print(f"{n:14s} {d}")


def cmd_music(a):
    from .music import make_music
    info = make_music(Path(a.out), a.dur, a.mood, a.bpm, a.drop, a.seed)
    print(json.dumps({k: v for k, v in info.items() if k != "beats"}))
    print("beats:", " ".join(f"{b:.3f}" for b in info["beats"]))


def cmd_motion(a):
    from .motion import render_scene
    render_scene(Path(a.scene), Path(a.out))


def cmd_review(a):
    from .review import review
    r = review(Path(a.video), Path(a.plan) if a.plan else None)
    if a.json:
        print(json.dumps(r, indent=1))
        return
    verdict = "PASS" if r["pass"] else ("NOT READY: blocked by " + ", ".join(r["blockers"]) if r["blockers"]
                                         else "NOT READY (needs 85)")
    print(f"Director's review: {r['score']}/100  {verdict}")
    for c in r["checks"]:
        mark = "ok " if c["score"] >= 0.999 else ("!! " if c["critical"] and c["score"] < 0.7 else
                                                   ("~  " if c["score"] >= 0.6 else "X  "))
        print(f"  {mark}{c['check']:34s} {c['detail']}")
    if r["fixes"]:
        print("Fix, most important first:")
        for f in r["fixes"]:
            print(f"  - {f}")
    print("Check by eye:")
    for m in r["manual"]:
        print(f"  - {m}")
    if not r["pass"]:
        sys.exit(1)


def cmd_promo(a):
    from .promo import run_promo
    r = run_promo(Path(a.brief), skip_build=a.skip_build)
    print(r["video"])


def cmd_ref(a):
    from .reference import analyse
    print(json.dumps(analyse(Path(a.video)), indent=1))


def cmd_multicam(a):
    from .multicam import SHOTS, angle_sheet, build_plan
    if a.list:
        for k, v in SHOTS.items():
            print(f"{k:14} {v['about']}")
        return
    angles = a.angles.split(",") if a.angles else None
    if a.sheet:
        print(angle_sheet(a.video, a.sheet, at=a.at, angles=angles, fmt=a.format))
        if not a.out:
            return
    extra = a.extra.split(",") if a.extra else None
    offsets = [float(x) for x in a.offsets.split(",")] if a.offsets else None
    plan = build_plan(a.video, a.out or "plan.json", start=a.start, end=a.end, cut=a.cut, angles=angles,
                      extra=extra, offsets=offsets, fmt=a.format, grade=a.grade, captions=not a.no_captions,
                      min_shot=a.min_shot, max_shot=a.max_shot)
    for i, s in enumerate(plan["timeline"]):
        print(f"  shot {i + 1:2}  {s['in']:7.2f}-{s['out']:7.2f}s  {s['_angle']}")
    print(a.out or "plan.json")


def cmd_grades(a):
    from .grades import GRADES
    for n, g in GRADES.items():
        print(f"{n:10s} {g['desc']}")


def cmd_tts(a):
    from .tts import VOICES, synthesize
    if a.list:
        for n, (_, d) in VOICES.items():
            print(f"{n:38s} {d}")
        return
    text = Path(a.text_file).read_text() if a.text_file else a.text
    if not text:
        raise StudioError("Give the script as text or with --text-file")
    p = synthesize(text, a.out, a.voice, a.speed)
    print(f"{p}  ({probe(p).duration:.2f}s)")


def cmd_validate(a):
    from .plan import load_plan
    p = load_plan(a.plan)
    _print({"ok": True, "size": f"{p.width}x{p.height}", "fps": p.fps, "duration": round(p.duration, 2),
            "segments": len(p.segments), "titles": len(p.titles), "sfx": len(p.sfx),
            "captions": p.captions.style if p.captions else None,
            "music": str(p.music.path) if p.music else None, "output": str(p.output)})


def cmd_render(a):
    from .render import render
    render(a.plan, draft=a.draft, output=a.out, keep_work=a.keep_work)


def cmd_sheet(a):
    from .qc import contact_sheet
    times = [float(x) for x in a.at.split(",")] if a.at else None
    out = a.out or str(Path(a.video).with_suffix("")) + "_sheet.jpg"
    print(contact_sheet(a.video, out, times=times, every=a.every, count=a.count))


def cmd_qc(a):
    from .qc import report
    r = report(a.video, a.lufs)
    _print(r)
    if not r["ok"]:
        sys.exit(2)


def cmd_cover(a):
    from .cover import make_cover
    from .plan import load_brand
    brand = load_brand(Path(a.video).resolve().parent, {})
    size = (1080, 1920) if a.format == "reel" else (1080, 1350) if a.format == "portrait" else (1080, 1080)
    print(make_cover(a.video, a.out, a.at, a.title or "", brand, size,
                     [w.strip() for w in a.accent.split(",")] if a.accent else None, a.position))


def cmd_new(a):
    d = ROOT / "projects" / a.name
    if d.exists():
        raise StudioError(f"{d} already exists")
    (d / "raw").mkdir(parents=True)
    (d / "out").mkdir()
    tpl = json.loads((ROOT / "templates" / "plan.reel.json").read_text())
    (d / "plan.json").write_text(json.dumps(tpl, indent=2))
    (d / "brief.md").write_text((ROOT / "templates" / "brief.md").read_text())
    print(f"Created {d}\n  put footage in {d / 'raw'}\n  brief: {d / 'brief.md'}\n  plan:  {d / 'plan.json'}")


def cmd_doctor(a):
    ok = True
    for tool in ("ffmpeg", "ffprobe"):
        found = shutil.which(tool)
        print(f"{'ok ' if found else 'MISSING'} {tool}")
        ok &= bool(found)
    for mod, label, required in [("cv2", "OpenCV", True), ("numpy", "numpy", True), ("PIL", "Pillow", True),
                                 ("faster_whisper", "faster-whisper (captions, auto-cut)", False),
                                 ("piper", "Piper (offline voiceover)", False)]:
        try:
            __import__(mod)
            print(f"ok  {label}")
        except ImportError:
            print(f"{'MISSING' if required else 'optional, not installed:'} {label}")
            ok &= not required
    yunet = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
    print(f"{'ok ' if yunet.exists() else 'MISSING'} face model")
    effects = Path.home() / ".claude" / "skills" / "effects" / "SKILL.md"
    print(f"{'ok ' if effects.exists() else 'optional, not installed:'} effects skill (56 signature effects)")
    sys.exit(0 if ok else 1)


def main(argv=None):
    p = argparse.ArgumentParser(prog="studio", description="Plan-driven video editing engine.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("probe", help="media info as JSON"); s.add_argument("file"); s.set_defaults(fn=cmd_probe)
    s = sub.add_parser("transcribe", help="word-level transcript (+ .srt)")
    s.add_argument("file"); s.add_argument("--model", default="small"); s.add_argument("--language")
    s.add_argument("--out"); s.add_argument("--cache"); s.set_defaults(fn=cmd_transcribe)
    s = sub.add_parser("autocut", help="ranges to keep with silences and fillers removed")
    s.add_argument("file"); s.add_argument("--words", help="transcript .words.json (else transcribes)")
    s.add_argument("--src", help="source name to emit ready-to-paste timeline entries")
    s.add_argument("--max-pause", type=float, default=0.35); s.add_argument("--keep-fillers", action="store_true")
    s.add_argument("--no-transcript", action="store_true", help="silence detection only")
    s.add_argument("--model", default="small"); s.set_defaults(fn=cmd_autocut)
    s = sub.add_parser("silences", help="silent ranges"); s.add_argument("file")
    s.add_argument("--noise", type=float, default=-35); s.add_argument("--min", type=float, default=0.35)
    s.set_defaults(fn=cmd_silences)
    s = sub.add_parser("scenes", help="shot-change times"); s.add_argument("file")
    s.add_argument("--threshold", type=float, default=0.3); s.set_defaults(fn=cmd_scenes)
    s = sub.add_parser("beats", help="tempo and beat times of a music track"); s.add_argument("file")
    s.add_argument("--all", action="store_true"); s.set_defaults(fn=cmd_beats)
    s = sub.add_parser("faces", help="face track (debug)"); s.add_argument("file")
    s.add_argument("--start", type=float, default=0); s.add_argument("--end", type=float); s.set_defaults(fn=cmd_faces)
    s = sub.add_parser("sfx", help="list built-in sound effects, or print one's path")
    s.add_argument("name", nargs="?"); s.set_defaults(fn=cmd_sfx)
    s = sub.add_parser("music", help="original music bed (lofi | dreamy | upbeat), prints beat times")
    s.add_argument("out"); s.add_argument("--dur", type=float, required=True)
    s.add_argument("--mood", default="lofi"); s.add_argument("--bpm", type=float)
    s.add_argument("--drop", type=float, help="seconds: filtered intro until here, then drums come in")
    s.add_argument("--seed", type=int, default=7); s.set_defaults(fn=cmd_music)
    s = sub.add_parser("motion", help="render a motion-graphics scene (3D phone, kinetic type, logo)")
    s.add_argument("scene"); s.add_argument("out"); s.set_defaults(fn=cmd_motion)
    s = sub.add_parser("review", help="director's review: score a render against pro standards (85+, no blockers)")
    s.add_argument("video"); s.add_argument("--plan"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_review)
    s = sub.add_parser("promo", help="app/product promo reel from a short brief (3D phones, kinetic type, end card)")
    s.add_argument("brief"); s.add_argument("--skip-build", action="store_true",
                                            help="keep hand-edited scenes/plan, just re-render")
    s.set_defaults(fn=cmd_promo)
    s = sub.add_parser("ref", help="break down a reference reel: pace, motion, sound density, palette, frame grid")
    s.add_argument("video"); s.set_defaults(fn=cmd_ref)
    s = sub.add_parser("multicam", help="one take -> a cut between camera angles (virtual or real files)")
    s.add_argument("video", nargs="?")
    s.add_argument("--out", help="plan.json to write (default ./plan.json)")
    s.add_argument("--cut", default="phrases", help="phrases | every:N | beats:FILE[:N]")
    s.add_argument("--angles", help="comma list, e.g. medium,close,wide,extreme-close (see --list)")
    s.add_argument("--extra", help="comma list of more angle files of the same moment")
    s.add_argument("--offsets", help="seconds each extra file is ahead of the master (sync)")
    s.add_argument("--start", type=float, default=0.0)
    s.add_argument("--end", type=float)
    s.add_argument("--format", default="reel")
    s.add_argument("--grade", default="natural")
    s.add_argument("--min-shot", type=float, default=1.2)
    s.add_argument("--max-shot", type=float, default=3.5)
    s.add_argument("--no-captions", action="store_true")
    s.add_argument("--sheet", help="also write an angle sheet image (one frame through every angle)")
    s.add_argument("--at", type=float, default=0.0, help="time of the frame used for the angle sheet")
    s.add_argument("--list", action="store_true", help="list the angles")
    s.set_defaults(fn=cmd_multicam)
    s = sub.add_parser("grades", help="list colour grades"); s.set_defaults(fn=cmd_grades)
    s = sub.add_parser("tts", help="offline voiceover (Piper)")
    s.add_argument("text", nargs="?"); s.add_argument("--text-file"); s.add_argument("--out", default="vo.wav")
    s.add_argument("--voice", default="en_US-lessac-medium"); s.add_argument("--speed", type=float, default=1.0)
    s.add_argument("--list", action="store_true"); s.set_defaults(fn=cmd_tts)
    s = sub.add_parser("validate", help="check a plan without rendering"); s.add_argument("plan")
    s.set_defaults(fn=cmd_validate)
    s = sub.add_parser("render", help="render a plan"); s.add_argument("plan")
    s.add_argument("--draft", action="store_true", help="half resolution, fast: for review")
    s.add_argument("--out"); s.add_argument("--keep-work", action="store_true"); s.set_defaults(fn=cmd_render)
    s = sub.add_parser("sheet", help="contact sheet of frames for review"); s.add_argument("video")
    s.add_argument("--at", help="comma-separated times"); s.add_argument("--every", type=float)
    s.add_argument("--count", type=int, default=12); s.add_argument("--out"); s.set_defaults(fn=cmd_sheet)
    s = sub.add_parser("qc", help="technical delivery check"); s.add_argument("video")
    s.add_argument("--lufs", type=float, default=-14); s.set_defaults(fn=cmd_qc)
    s = sub.add_parser("cover", help="cover / thumbnail image"); s.add_argument("video")
    s.add_argument("--at", type=float, default=1.0); s.add_argument("--title"); s.add_argument("--accent")
    s.add_argument("--format", default="reel", choices=["reel", "portrait", "square"])
    s.add_argument("--position", default="upper", choices=["upper", "center", "lower"])
    s.add_argument("--out", default="cover.jpg"); s.set_defaults(fn=cmd_cover)
    s = sub.add_parser("new", help="start a project folder"); s.add_argument("name"); s.set_defaults(fn=cmd_new)
    s = sub.add_parser("doctor", help="check the installation"); s.set_defaults(fn=cmd_doctor)

    a = p.parse_args(argv)
    try:
        a.fn(a)
    except StudioError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
