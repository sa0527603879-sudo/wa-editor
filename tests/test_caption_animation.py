from pathlib import Path
from app.edl import EditDecisionList, Segment, Caption, AudioPlan
from app.captions import build_ass


def _edl(c):
    return EditDecisionList(project_id="p", segments=[Segment(source_start=0, source_end=5)],
                            captions=[c], overlays=[], audio=AudioPlan())


def test_pop_and_emphasis(tmp_path):
    out = build_ass(_edl(Caption(start=0, end=2, text="זה משפט חשוב מאוד", animate="pop", emphasis="חשוב")), tmp_path / "a.ass")
    t = out.read_text(encoding="utf-8")
    assert "\\t(0,140" in t and "&H0000D7FF&" in t and "חשוב" in t


def test_emphasis_not_in_text_is_ignored(tmp_path):
    out = build_ass(_edl(Caption(start=0, end=2, text="שלום עולם", emphasis="בדוי")), tmp_path / "b.ass")
    t = out.read_text(encoding="utf-8")
    assert "בדוי" not in t and "D7FF" not in t


def test_default_unchanged(tmp_path):
    out = build_ass(_edl(Caption(start=0, end=2, text="שלום עולם")), tmp_path / "c.ass")
    assert "\\fscx82" not in out.read_text(encoding="utf-8")
