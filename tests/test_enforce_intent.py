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
