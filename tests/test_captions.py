from pathlib import Path
from app.edl import EditDecisionList, Segment, Caption, Overlay
from app.captions import build_ass

def test_hebrew_phrase_caption_preserved(tmp_path):
    e = EditDecisionList(project_id="p", segments=[Segment(source_start=0, source_end=5)],
                         captions=[Caption(start=0.5, end=2.5, text="זה משפט בעברית, עם פסיק וסוף."),
                                   Caption(start=2.5, end=4.0, text="ביטוי שני {מיוחד}")],
                         overlays=[Overlay(start=0, end=2, text="איור: רוח", position="top-right")])
    ass = build_ass(e, tmp_path / "c.ass").read_text(encoding="utf-8")
    assert "זה משפט בעברית, עם פסיק וסוף." in ass
    assert "(מיוחד)" in ass and "{מיוחד}" not in ass  # braces neutralized
    assert "0:00:00.50,0:00:02.50" in ass
    assert "overlay-tr" in ass

def test_no_karaoke_word_splitting(tmp_path):
    e = EditDecisionList(project_id="p", segments=[Segment(source_start=0, source_end=5)],
                         captions=[Caption(start=0, end=1, text="משפט שלם נשאר שלם")])
    ass = build_ass(e, tmp_path / "c.ass").read_text(encoding="utf-8")
    assert "\\k" not in ass  # no karaoke tags that trigger RTL word reversal

def test_long_caption_wraps(tmp_path):
    e = EditDecisionList(project_id="p", segments=[Segment(source_start=0, source_end=9)],
                         captions=[Caption(start=0, end=4, text="משפט ארוך מאוד בעברית שאמור להתפצל לשתי שורות כדי שלא יצא מהמסך")])
    ass = build_ass(e, tmp_path / "w.ass").read_text(encoding="utf-8")
    assert "\\N" in ass
