from app.edl import EditDecisionList, Segment, Caption, AudioPlan
from app.planner import apply_motion, _instruction_supported


def _edl():
    caps = [Caption(start=i * 3.0, end=i * 3.0 + 2.5, text="זה משפט חשוב מאוד לבדיקה") for i in range(4)]
    return EditDecisionList(project_id="p", segments=[Segment(source_start=0, source_end=12)], captions=caps, audio=AudioPlan())


def test_caption_only_stays_static():
    e = apply_motion(_edl(), "ערוך עם כתוביות")
    assert all(c.animate is None for c in e.captions) and e.zooms == []


def test_animated_captions_and_zoom_when_requested():
    e = apply_motion(_edl(), "כתוביות מונפשות עם זום")
    assert all(c.animate == "pop" and c.emphasis for c in e.captions)
    assert len(e.zooms) == 2 and e.zooms[0].start == 0.0


def test_instruction_supported():
    assert _instruction_supported("כתוביות מונפשות עם זום")
