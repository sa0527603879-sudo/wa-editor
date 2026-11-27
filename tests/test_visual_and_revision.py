import json, subprocess
from pathlib import Path
import pytest
from app.captions import build_ass, caption_style, KNOWN_STYLES
from app.edl import EditDecisionList
from app.pipeline import run_edit, run_edit_revision
from app.transcribe import Transcript, Segment
from app import dialog

SAMPLE = Path(__file__).parent / "sample.mp4"
TR = Transcript(language="he", segments=[Segment(start=0.2, end=2.4, text="משפט ראשון לבדיקה."),
                                         Segment(start=5.0, end=7.4, text="משפט שני לבדיקה.")])

def test_unknown_caption_style_never_reaches_libass(tmp_path):
    assert caption_style("bold") == "phrase" and caption_style("overlay-tr") == "phrase"
    edl = EditDecisionList(project_id="p", segments=[{"source_start": 0, "source_end": 5}],
                           captions=[{"start": 0, "end": 2, "text": "שלום עולם", "style": "bold"}])
    ass = build_ass(edl, tmp_path / "c.ass").read_text()
    assert ",phrase,," in ass and ",bold,," not in ass

def _caption_rows(video: Path, t: float, tmp: Path) -> int:
    """Height in px of the bright caption text band in the lower third of a 1080x1920 frame."""
    png = tmp / "f.png"
    subprocess.run(["ffmpeg", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1", "-vf", "crop=1080:700:0:1220,format=gray", "-f", "rawvideo", str(png)],
                   check=True, capture_output=True)
    raw = png.read_bytes()
    rows = [any(raw[y * 1080 + x] > 235 for x in range(0, 1080, 2)) for y in range(700)]
    return sum(rows)

@pytest.mark.skipif(not SAMPLE.exists(), reason="no sample")
def test_invented_style_caption_is_readable_size(tmp_path, monkeypatch):
    # an EDL as a model might return it: invented style name; the render must still be readable
    from app.render import render
    from app.library import Library
    edl = EditDecisionList(project_id="p", segments=[{"source_start": 0, "source_end": 6}],
                           captions=[{"start": 0.5, "end": 5, "text": "שלום וברוכים הבאים", "style": "bold"}])
    out = tmp_path / "o.mp4"
    render(edl, SAMPLE, tmp_path / "w", Library(Path(__file__).parent.parent / "library"), out)
    assert _caption_rows(out, 2.0, tmp_path) >= 50  # one-line readable caption measures ~59 rows; the broken tiny default measured 36 (two lines)

def test_merge_instructions_replaces_same_kind_keeps_rest():
    m = dialog.merge_instructions(["כתוביות, תקצר את הרגעים השקטים"], "תקצר ל-5 שניות")
    assert "כתוביות" in m and "5 שניות" in m and "השקטים" not in m
    m2 = dialog.merge_instructions(["כתוביות, תקצר את הרגעים השקטים"], "תוסיף זום")
    assert "השקטים" in m2 and "זום" in m2
    assert dialog.is_motion_only("תוסיף זום") and not dialog.is_motion_only("תחתוך ל-5 שניות")

@pytest.mark.skipif(not SAMPLE.exists(), reason="no sample")
def test_motion_revision_keeps_earlier_cut(tmp_path):
    r = run_edit(SAMPLE, "כתוביות, תקצר את הרגעים השקטים", tmp_path, transcript_override=TR)
    first_dur = r["qc"]["duration"]
    assert first_dur < 9.5  # silence actually removed from the 10s sample
    proj = Path(r["project"])
    rev = run_edit_revision(proj, "תוסיף זום", tmp_path)
    assert rev["planner_source"] == "revision-on-previous-edl"
    q = json.loads((proj / "qc-r1.json").read_text())
    assert abs(q["duration"] - first_dur) < 0.6          # the cut survived the revision
    assert json.loads((proj / "edl-r1.json").read_text())["zooms"]
    assert rev["fulfillment"]["done"] and not rev["fulfillment"]["missing"]

def test_fulfillment_reports_missing_emphasis():
    edl = EditDecisionList(project_id="p", segments=[{"source_start": 0, "source_end": 5}],
                           captions=[{"start": 0, "end": 2, "text": "שלום עולם"}])
    f = dialog.fulfillment("כתוביות, תדגיש מילים חשובות", edl, 5.0)
    assert f["partial"] and "הדגשת מילים" in f["missing"] and "כתוביות" in f["done"]
    assert "לא בוצע" in dialog.fulfillment_text(f)
