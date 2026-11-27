from pathlib import Path
from app.edl import EditDecisionList, Segment, Overlay
from app.captions import build_ass

def test_animated_overlay_has_fade_transform(tmp_path):
    e = EditDecisionList(project_id="p", segments=[Segment(source_start=0, source_end=5)],
                         overlays=[Overlay(start=1, end=3, text="איור: רוח", position="top-right")])
    ass = build_ass(e, tmp_path / "o.ass").read_text(encoding="utf-8")
    assert "\\fad(180,220)" in ass
    assert "איור: רוח" in ass

def test_unanimated_overlay_plain(tmp_path):
    e = EditDecisionList(project_id="p", segments=[Segment(source_start=0, source_end=5)],
                         overlays=[Overlay(start=1, end=3, text="תווית", animate=False)])
    ass = build_ass(e, tmp_path / "o.ass").read_text(encoding="utf-8")
    assert "\\fad" not in ass
