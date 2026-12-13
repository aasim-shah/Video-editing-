"""Turn a plan into a finished video.

1. Render each segment (framing, camera moves, grade) to a near-lossless intermediate.
2. Mix audio: dialogue (with transitions) + voiceover + music ducked under speech + sound effects.
3. Measure loudness and master to the platform target (two-pass EBU R128).
4. Join the segments with transitions, add finishing, overlays, titles and captions, encode.
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import numpy as np

from .grades import finish_filters
from .media import FONTS_DIR, TO_BT709, StudioError, probe, require_ffmpeg, run
from .plan import Plan, load_plan
from .segments import RenderSettings, render_segment
from .sfx import sfx_path
from .titles import build_ass
from .transcribe import to_srt, words_for_plan


def fpath(p: Path | str) -> str:
    """Escape a path for use inside an ffmpeg filter argument."""
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,").replace("[", "\\[").replace("]", "\\]")


def db(gain_db: float) -> str:
    return f"{10 ** (gain_db / 20):.5f}"


def _segment_durations(paths: list[Path]) -> list[float]:
    return [probe(p).duration for p in paths]


def join_plan(plan: Plan, durs: list[float]) -> tuple[list[tuple[str, float, float]], float]:
    """For each join between segment i-1 and i: (xfade name or 'concat', duration, offset). Returns joins, total."""
    joins = []
    length = durs[0]
    for i in range(1, len(durs)):
        tr = plan.segments[i].transition
        if tr.xfade and tr.dur > 0:
            offset = length - tr.dur
            joins.append((tr.xfade, tr.dur, offset))
            length = length + durs[i] - tr.dur
        else:
            joins.append(("concat", 0.0, length))
            length += durs[i]
    return joins, length


def build_audio_graph(plan: Plan, seg_files: list[Path], durs: list[float], total: float) -> tuple[list[str], str]:
    """ffmpeg input args and filter_complex for the full mix (pre-mastering)."""
    args: list[str] = []
    f: list[str] = []
    n = len(seg_files)
    for p in seg_files:
        args += ["-i", str(p)]
    # dialogue bus: segment audio joined with the same transitions as the picture
    joins, _ = join_plan(plan, durs)
    prev = "[0:a]"
    for i, (kind, d, _off) in enumerate(joins, start=1):
        out = f"[d{i}]"
        if kind == "concat":
            f.append(f"{prev}[{i}:a]concat=n=2:v=0:a=1{out}")
        else:
            f.append(f"{prev}[{i}:a]acrossfade=d={d:.4f}:c1=tri:c2=tri{out}")
        prev = out
    dia = ["highpass=f=70"]
    if plan.audio.denoise:
        dia.append("afftdn=nf=-28:tn=1")
    if plan.audio.enhance_dialogue:
        dia += ["equalizer=f=250:t=q:w=1.2:g=-2", "equalizer=f=3800:t=q:w=1.0:g=2.5",
                "acompressor=threshold=-20dB:ratio=3:attack=6:release=120:makeup=2"]
    f.append(f"{prev}{','.join(dia)}[dialogue]")
    speech = ["[dialogue]"]
    idx = n

    for k, vo in enumerate(plan.voiceover):
        args += ["-i", str(vo.path)]
        chain = [f"atrim=start={vo.src_in:.3f}", "asetpts=PTS-STARTPTS", "aresample=48000",
                 "aformat=channel_layouts=stereo", "highpass=f=70"]
        if plan.audio.enhance_dialogue:
            chain += ["equalizer=f=3800:t=q:w=1.0:g=2", "acompressor=threshold=-18dB:ratio=3:attack=5:release=100:makeup=2"]
        if vo.gain_db:
            chain.append(f"volume={db(vo.gain_db)}")
        if vo.fade_in:
            chain.append(f"afade=t=in:d={vo.fade_in:.3f}")
        chain.append(f"adelay={int(vo.start * 1000)}:all=1")
        f.append(f"[{idx}:a]{','.join(chain)}[vo{k}]")
        speech.append(f"[vo{k}]")
        idx += 1

    if len(speech) > 1:
        f.append(f"{''.join(speech)}amix=inputs={len(speech)}:normalize=0:duration=longest[speechmix]")
        speech_label = "[speechmix]"
    else:
        speech_label = "[dialogue]"

    beds = []
    if plan.music:
        m = plan.music
        if m.loop:
            args += ["-stream_loop", "-1"]
        args += ["-i", str(m.path)]
        length = max(total - m.start, 0.1)
        chain = [f"atrim=start={m.src_in:.3f}:duration={length:.3f}", "asetpts=PTS-STARTPTS", "aresample=48000",
                 "aformat=channel_layouts=stereo", f"volume={db(m.gain_db)}"]
        if m.fade_in:
            chain.append(f"afade=t=in:d={m.fade_in:.3f}")
        if m.fade_out:
            chain.append(f"afade=t=out:st={max(length - m.fade_out, 0):.3f}:d={m.fade_out:.3f}")
        chain.append(f"adelay={int(m.start * 1000)}:all=1")
        f.append(f"[{idx}:a]{','.join(chain)}[music_raw]")
        idx += 1
        if m.duck:
            # Sidechain: speech pushes the music down, it breathes back up in the gaps.
            ratio = min(20.0, max(2.0, m.duck_db / 1.2))
            f.append(f"{speech_label}asplit=2[speech_out][speech_key]")
            f.append(f"[music_raw][speech_key]sidechaincompress=threshold=0.015:ratio={ratio:.1f}:attack=15:release=400:"
                     f"knee=4:makeup=1[music]")
            speech_label = "[speech_out]"
        else:
            f.append("[music_raw]anull[music]")
        beds.append("[music]")

    for k, s in enumerate(plan.sfx):
        p = s.path or sfx_path(s.name)
        args += ["-i", str(p)]
        f.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={db(s.gain_db - 4)},"
                 f"adelay={int(s.at * 1000)}:all=1[sfx{k}]")
        beds.append(f"[sfx{k}]")
        idx += 1

    parts = [speech_label, *beds]
    if len(parts) > 1:
        f.append(f"{''.join(parts)}amix=inputs={len(parts)}:normalize=0:duration=first:dropout_transition=0[mixed]")
        last = "[mixed]"
    else:
        last = speech_label
    f.append(f"{last}apad,atrim=0:{total:.4f},asetpts=PTS-STARTPTS[aout]")
    return args, ";".join(f)


def measure_loudness(wav: Path, target: float, tp: float) -> dict | None:
    proc = run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af",
                f"loudnorm=I={target}:TP={tp}:LRA=11:print_format=json", "-f", "null", "-"])
    text = proc.stderr.decode("utf-8", "replace")
    start = text.rfind("{")
    if start < 0:
        return None
    data = json.loads(text[start:text.rfind("}") + 1])
    if data.get("input_i") in ("-inf", "inf") or float(data["input_i"]) < -70:
        return None  # silence: nothing to normalise
    return data


def overlay_xy(pos, W: int, H: int, w: int, margin: float) -> tuple[str, str]:
    if isinstance(pos, (list, tuple)):
        return f"{float(pos[0]) * W:.0f}-w/2", f"{float(pos[1]) * H:.0f}-h/2"
    m = int(margin * W)
    xs = {"left": f"{m}", "center": "(W-w)/2", "right": f"W-w-{m}"}
    ys = {"top": f"{int(margin * H * 1.6)}", "center": "(H-h)/2", "bottom": f"H-h-{int(margin * H * 2.4)}"}
    parts = pos.split("-") if pos != "center" else ["center", "center"]
    if len(parts) == 1:
        parts = [parts[0], "center"] if parts[0] in ("top", "bottom") else ["center", parts[0]]
    v, h = parts[0], parts[1]
    return xs.get(h, xs["center"]), ys.get(v, ys["center"])


def render(plan_path: str | Path, *, draft: bool = False, output: str | Path | None = None,
           keep_work: bool = False, log=print) -> Path:
    require_ffmpeg()
    t0 = time.time()
    plan = load_plan(plan_path)
    W, H = plan.width, plan.height
    if draft:
        W, H = (W // 2) // 2 * 2, (H // 2) // 2 * 2
    rs = RenderSettings(W, H, plan.fps, draft)
    out = Path(output).resolve() if output else plan.output
    if draft and not output:
        out = out.with_name(out.stem + "_draft" + out.suffix)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = plan.base_dir / "work" / Path(plan_path).stem
    cache = plan.base_dir / "work" / "cache"
    work.mkdir(parents=True, exist_ok=True)

    log(f"Rendering {Path(plan_path).name}: {len(plan.segments)} segments, {plan.duration:.1f}s, {W}x{H}@{plan.fps}"
        + (" (draft)" if draft else ""))

    # 1. segments
    seg_files = []
    face_parts = []
    want_faces = bool(plan.titles) or bool(plan.captions)
    for seg in plan.segments:
        log(f"  [{seg.index + 1}/{len(plan.segments)}] {seg.path.name} {seg.src_in:.2f}-{seg.src_out:.2f}s"
            f" fit={seg.fit}{' motion=' + seg.motion if seg.motion != 'none' else ''}"
            f"{' punch x' + str(len(seg.punches)) if seg.punches else ''}")
        f_out, faces = render_segment(seg, plan, rs, work, log, want_faces)
        seg_files.append(f_out)
        face_parts.append(faces)
    durs = _segment_durations(seg_files)
    joins, total = join_plan(plan, durs)
    # face positions on the output timeline (for keeping text off faces)
    timeline_faces = np.full((int(round(total * plan.fps)) + 2, 3), np.nan)
    for start, faces in zip(plan.segment_starts(), face_parts):
        if faces is not None:
            i0 = int(round(start * plan.fps))
            k = min(len(faces), len(timeline_faces) - i0)
            timeline_faces[i0:i0 + k] = faces[:k]

    # 2. audio mix
    log("  mixing audio" + (" (music ducked under speech)" if plan.music and plan.music.duck else ""))
    a_args, a_graph = build_audio_graph(plan, seg_files, durs, total)
    mix = work / "mix.wav"
    run(["ffmpeg", "-v", "error", "-y", *a_args, "-filter_complex", a_graph, "-map", "[aout]",
         "-c:a", "pcm_s24le", "-ar", "48000", str(mix)])

    # 3. loudness
    loud = measure_loudness(mix, plan.audio.loudness, plan.audio.true_peak)
    if loud:
        log(f"  mastering loudness: {float(loud['input_i']):.1f} -> {plan.audio.loudness:.0f} LUFS")
        a_master = (f"loudnorm=I={plan.audio.loudness}:TP={plan.audio.true_peak}:LRA=11:"
                    f"measured_I={loud['input_i']}:measured_TP={loud['input_tp']}:measured_LRA={loud['input_lra']}:"
                    f"measured_thresh={loud['input_thresh']}:offset={loud['target_offset']}:linear=true,"
                    # brick-wall safety: sharp SFX transients and the AAC encoder can overshoot the ceiling,
                    # so limit at 4x oversampling (catches inter-sample peaks) with a little headroom
                    f"aresample=192000,alimiter=limit={10 ** ((plan.audio.true_peak - 1.5) / 20):.4f}:"
                    f"attack=0.1:release=40:level=false,aresample=48000")
    else:
        a_master = "anull"

    # 4. captions + titles
    caption_words = []
    if plan.captions:
        log("  building captions")
        caption_words = words_for_plan(plan, cache, log)
        caption_words = [w for w in caption_words if w["s"] < total]
        if not caption_words:
            log("  (no speech found for captions)")
    ass_text = build_ass(plan, W, H, caption_words, timeline_faces, log)
    ass_file = work / "titles.ass"
    ass_file.write_text(ass_text, encoding="utf-8")

    # 5. picture: join, finish, overlays, titles
    v_args: list[str] = []
    f: list[str] = []
    for i, p in enumerate(seg_files):
        v_args += ["-i", str(p)]
        f.append(f"[{i}:v]settb=AVTB,setpts=PTS-STARTPTS,fps={plan.fps},format=yuv420p[v{i}]")
    prev = "[v0]"
    for i, (kind, d, off) in enumerate(joins, start=1):
        o = f"[j{i}]"
        if kind == "concat":
            f.append(f"{prev}[v{i}]concat=n=2:v=1:a=0,settb=AVTB,fps={plan.fps}{o}")
        else:
            f.append(f"{prev}[v{i}]xfade=transition={kind}:duration={d:.4f}:offset={off:.4f}{o}")
        prev = o
    fin = finish_filters(plan.finish, W, H, total)
    if fin:
        f.append(f"{prev}{','.join(fin)}[fin]")
        prev = "[fin]"
    idx = len(seg_files)
    for k, ov in enumerate(plan.overlays):
        v_args += ["-loop", "1", "-t", f"{total:.3f}", "-i", str(ov.path)]
        ow = int(ov.width * W) // 2 * 2
        end = min(ov.end, total)
        chain = [f"scale={ow}:-2", "format=rgba"]
        if ov.opacity < 1:
            chain.append(f"colorchannelmixer=aa={ov.opacity:.3f}")
        if ov.anim == "fade":
            chain.append(f"fade=t=in:st={ov.start:.3f}:d=0.3:alpha=1")
            chain.append(f"fade=t=out:st={max(end - 0.3, ov.start):.3f}:d=0.3:alpha=1")
        chain += [TO_BT709, "format=yuva420p"]       # matched to the video, not ffmpeg's BT.601 default
        f.append(f"[{idx}:v]{','.join(chain)}[ov{k}]")
        x, y = overlay_xy(ov.pos, W, H, ow, ov.margin)
        f.append(f"{prev}[ov{k}]overlay=x={x}:y={y}:enable='between(t,{ov.start:.3f},{end:.3f})'[o{k}]")
        prev = f"[o{k}]"
        idx += 1
    if plan.titles or caption_words:
        f.append(f"{prev}ass=filename='{fpath(ass_file)}':fontsdir='{fpath(FONTS_DIR)}'[titled]")
        prev = "[titled]"
    f.append(f"{prev}format=yuv420p[vout]")
    v_args += ["-i", str(mix)]
    f.append(f"[{idx}:a]{a_master}[aout]")

    log("  encoding final video")
    enc = (["-c:v", "libx264", "-preset", "ultrafast", "-crf", "26"] if draft else
           ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M",
            "-profile:v", "high", "-x264-params", "aq-mode=3"])
    run(["ffmpeg", "-v", "error", "-y", *v_args, "-filter_complex", ";".join(f),
         "-map", "[vout]", "-map", "[aout]", *enc, "-pix_fmt", "yuv420p", "-r", str(plan.fps),
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
         "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-t", f"{total:.4f}",
         "-movflags", "+faststart", str(out)])

    if caption_words:
        out.with_suffix(".srt").write_text(to_srt(caption_words), encoding="utf-8")
    if not keep_work:
        for p in seg_files:
            p.unlink(missing_ok=True)
        mix.unlink(missing_ok=True)
    log(f"Done in {time.time() - t0:.0f}s -> {out}  ({total:.2f}s)")
    return out


def clean_work(base_dir: Path) -> None:
    shutil.rmtree(base_dir / "work", ignore_errors=True)
