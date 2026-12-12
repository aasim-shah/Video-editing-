"""Speech to text with word-level timestamps (faster-whisper, runs locally, MIT licensed).

Transcripts are cached per file, so re-renders and re-edits are instant. Words are mapped through
the edit (in/out points, speed) so captions always land on the right frame after cutting.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .media import MODELS_DIR, StudioError, probe
from .plan import Plan


def _cache_key(path: Path, model: str, language: str | None) -> str:
    st = path.stat()
    return hashlib.sha1(f"{path.resolve()}|{st.st_size}|{st.st_mtime}|{model}|{language}|v1".encode()).hexdigest()[:16]


def transcribe(path: str | Path, model: str = "small", language: str | None = None,
               cache_dir: Path | None = None, log=print) -> dict:
    """Return {"language", "duration", "text", "segments": [...], "words": [{"w","s","e","p"}]}."""
    path = Path(path)
    info = probe(path)
    if not info.has_audio:
        return {"language": language, "duration": info.duration, "text": "", "segments": [], "words": []}
    cache = None
    if cache_dir is not None:
        cache = Path(cache_dir) / f"transcript_{_cache_key(path, model, language)}.json"
        if cache.exists():
            return json.loads(cache.read_text())
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise StudioError("Transcription needs faster-whisper: run `scripts/setup.sh --full` "
                          "(or `.venv/bin/pip install faster-whisper`).")
    log(f"  transcribing {path.name} with whisper-{model} (first run downloads the model)...")
    wm = WhisperModel(model, device="cpu", compute_type="int8", download_root=str(MODELS_DIR / "whisper"))
    import numpy as np
    from .media import run
    pcm = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", "16000",
               "-f", "f32le", "-"]).stdout
    audio = np.frombuffer(pcm, np.float32)
    segments, meta = wm.transcribe(audio, language=language, word_timestamps=True, vad_filter=True,
                                   beam_size=5, condition_on_previous_text=False)
    out_segments, words = [], []
    for s in segments:
        out_segments.append({"s": round(float(s.start), 3), "e": round(float(s.end), 3), "text": s.text.strip()})
        for w in s.words or []:
            words.append({"w": w.word.strip(), "s": round(float(w.start), 3), "e": round(float(w.end), 3),
                          "p": round(float(w.probability), 3)})
        if words:
            words[-1]["brk"] = True  # sentence/segment boundary
    result = {
        "language": meta.language, "duration": round(info.duration, 3),
        "text": " ".join(s["text"] for s in out_segments), "segments": out_segments, "words": words,
    }
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(result, ensure_ascii=False))
    return result


def parse_srt(text: str) -> list[dict]:
    """SRT -> words with evenly spread timings inside each cue (good enough for captions)."""
    words = []
    blocks = re.split(r"\n\s*\n", text.strip().replace("\r", ""))
    ts = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
    for b in blocks:
        lines = b.strip().split("\n")
        for i, ln in enumerate(lines):
            m = ts.search(ln)
            if m:
                g = list(map(int, m.groups()))
                s = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
                e = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
                ws = " ".join(lines[i + 1:]).split()
                total = sum(len(w) + 1 for w in ws) or 1
                t = s
                for w in ws:
                    d = (e - s) * (len(w) + 1) / total
                    words.append({"w": w, "s": round(t, 3), "e": round(t + d, 3)})
                    t += d
                if words:
                    words[-1]["brk"] = True  # never run a caption across two cues
                break
    return words


def to_srt(words: list[dict], max_words: int = 7) -> str:
    from .titles import chunk_words
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    out = []
    for i, ch in enumerate(chunk_words(words, max_words, 42, max_dur=4.0), 1):
        out.append(f"{i}\n{ts(ch[0]['s'])} --> {ts(ch[-1]['e'])}\n{' '.join(w['w'] for w in ch)}\n")
    return "\n".join(out)


def words_for_plan(plan: Plan, cache_dir: Path, log=print) -> list[dict]:
    """Caption words on the OUTPUT timeline, following every cut and speed change."""
    c = plan.captions
    if c is None:
        return []
    if c.source == "dialogue":
        words = []
        starts = plan.segment_starts()
        for seg, start in zip(plan.segments, starts):
            if seg.kind != "video" or seg.mute or seg.reverse or seg.volume <= 0.01:
                continue
            tr = transcribe(seg.path, c.model, c.language, cache_dir, log)
            for w in tr["words"]:
                mid = (w["s"] + w["e"]) / 2
                if seg.src_in <= mid < seg.src_out:
                    s = start + (max(w["s"], seg.src_in) - seg.src_in) / seg.speed
                    e = start + (min(w["e"], seg.src_out) - seg.src_in) / seg.speed
                    words.append({"w": w["w"], "s": round(s, 3), "e": round(max(e, s + 0.05), 3),
                                  "brk": bool(w.get("brk")) or mid >= seg.src_out - 0.3})
        return sorted(words, key=lambda w: w["s"])
    if c.source == "voiceover":
        words = []
        for vo in plan.voiceover:
            tr = transcribe(vo.path, c.model, c.language, cache_dir, log)
            for w in tr["words"]:
                if w["s"] >= vo.src_in:
                    words.append({"w": w["w"], "s": round(vo.start + w["s"] - vo.src_in, 3),
                                  "e": round(vo.start + w["e"] - vo.src_in, 3), "brk": bool(w.get("brk"))})
        return sorted(words, key=lambda w: w["s"])
    p = Path(c.source)
    if not p.exists():
        raise StudioError(f"captions.source file not found: {p}")
    if p.suffix.lower() == ".srt":
        return parse_srt(p.read_text())
    data = json.loads(p.read_text())
    return data["words"] if isinstance(data, dict) else data
