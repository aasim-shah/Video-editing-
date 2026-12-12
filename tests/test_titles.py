import numpy as np

from studio.plan import parse_plan
from studio.titles import ass_color, ass_time, build_ass, chunk_words, place_off_face, title_style
from studio.transcribe import parse_srt, to_srt


def test_ass_basics():
    assert ass_color("#FFD400") == "&H0000D4FF"
    assert ass_time(3723.456) == "1:02:03.46"


def test_chunking_breaks_on_sentences_and_cues():
    words = [{"w": w, "s": i * 0.3, "e": i * 0.3 + 0.25} for i, w in enumerate("one two three. four five six".split())]
    chunks = chunk_words(words, max_words=5, max_chars=40)
    assert [len(c) for c in chunks] == [3, 3]
    words[1]["brk"] = True
    assert [len(c) for c in chunk_words(words, 5, 40)][0] == 2


def test_srt_roundtrip():
    words = parse_srt("1\n00:00:01,000 --> 00:00:02,000\nhello there friend\n")
    assert [w["w"] for w in words] == ["hello", "there", "friend"]
    assert words[0]["s"] == 1.0 and abs(words[-1]["e"] - 2.0) < 0.01 and words[-1]["brk"]
    assert "00:00:01,000 --> 00:00:02,000" in to_srt(words)


def test_build_ass_titles_and_captions(media):
    plan = parse_plan({
        "sources": {"t": "talk.mp4"}, "timeline": [{"src": "t"}],
        "titles": [{"text": "Big {hook}", "start": 0, "end": 2, "style": "hook", "highlight": ["hook"]},
                   {"text": "typed", "start": 0, "end": 1, "anim": "typewriter"}],
        "captions": {"source": "caps.srt", "style": "bold-pop", "max_words": 2}}, media)
    words = parse_srt((media / "caps.srt").read_text())
    ass = build_ass(plan, 1080, 1920, words)
    assert "PlayResY: 1920" in ass and "Style: caption" in ass
    hook_line = next(ln for ln in ass.splitlines() if "BIG" in ln)  # hook style is uppercase
    assert "(HOOK)" in hook_line and "{HOOK" not in hook_line  # literal braces can't inject ASS tags
    assert ass.count("Dialogue:") > 6
    assert "\\c&H0000D4FF&" in ass or "&H0000D4FF" in ass


def test_fillers_removed_from_captions(media):
    from studio.titles import caption_events, caption_style
    plan = parse_plan({"sources": {"t": "talk.mp4"}, "timeline": [{"src": "t"}], "captions": {"style": "clean"}}, media)
    words = [{"w": "So", "s": 0, "e": 0.2}, {"w": "um,", "s": 0.3, "e": 0.5}, {"w": "yes", "s": 0.6, "e": 0.8}]
    ev = "".join(caption_events(words, plan.captions, caption_style(plan.captions), 1080, 1920))
    assert "So" in ev and "yes" in ev and "um" not in ev


def test_titles_move_off_faces(media):
    plan = parse_plan({"sources": {"t": "talk.mp4"}, "timeline": [{"src": "t"}],
                       "titles": [{"text": "Hook", "start": 0, "end": 1, "style": "hook", "pos": "center"}]}, media)
    t = plan.titles[0]
    st, _ = title_style(t, {})
    faces = np.tile([0.5, 0.5, 0.2], (60, 1))  # a face right in the middle
    moved = place_off_face(t, st, 1080, 1920, faces, 30)
    assert moved is not None and abs(moved[1] - 0.5) > 0.15
    assert place_off_face(t, st, 1080, 1920, np.full((60, 3), np.nan), 30) is None
