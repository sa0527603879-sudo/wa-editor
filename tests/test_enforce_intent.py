from app.edl import EditDecisionList, Segment, AudioPlan
from app.planner import enforce_intent


def _edl(music="m1"):
    return EditDecisionList(project_id="p", segments=[Segment(source_start=0, source_end=5)],
                            captions=[], overlays=[], audio=AudioPlan(music_id=music))


def test_caption_only_strips_music_and_sfx():
    e = _edl()
    e.audio.sfx = [{"sfx_id": "s1", "at": 1.0}]
    out = enforce_intent(e, "ערוך עם כתוביות")
    assert out.audio.music_id is None and out.audio.sfx == []


def test_music_requested_kept():
    assert enforce_intent(_edl(), "תוסיף מוזיקה").audio.music_id == "m1"


def test_no_music_wins():
    assert enforce_intent(_edl(), "בלי מוזיקה").audio.music_id is None


class _R:
    music_mood_tags = ["chill"]


def test_loaded_mood_caption_only_no_music():
    assert enforce_intent(_edl(), "ערוך עם כתוביות", _R()).audio.music_id is None


def test_explicit_style_apply_keeps_music():
    assert enforce_intent(_edl(), "ערוך בסגנון שלמדת", _R()).audio.music_id == "m1"


def test_caption_only_restores_full_source():
    e = _edl()
    e.segments = [Segment(source_start=0, source_end=4.5)]
    out = enforce_intent(e, "ערוך עם כתוביות", None, 4.8)
    assert len(out.segments) == 1 and out.segments[0].source_end == 4.8


def test_explicit_trim_keeps_model_segments():
    e = _edl()
    e.segments = [Segment(source_start=1, source_end=3)]
    out = enforce_intent(e, "תקצר את הסרטון", None, 4.8)
    assert out.segments[0].source_start == 1
