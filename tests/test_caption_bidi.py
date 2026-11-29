"""Regression: Hebrew word order must survive in-line override tags
(emphasis colour + pop). Renders real frames with libass and reads them back
with Tesseract's Hebrew model. Skips when tesseract/heb is not installed."""
import shutil, subprocess
import pytest
from app.captions import build_ass, HEADER
from app.edl import EditDecisionList, Segment, Caption

def _has_heb():
    if not shutil.which("tesseract"):
        return False
    r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True)
    return "heb" in r.stdout.split()

def test_styles_use_auto_base_direction():
    styles = [l for l in HEADER.splitlines() if l.startswith("Style:")]
    assert styles and all(l.rsplit(",", 1)[1] == "-1" for l in styles)

CASES = [("זה משפט ראשון בעברית לבדיקה", "בעברית"),
         ("וזה משפט שני קצת יותר ארוך", "משפט"),
         ("והמשפט האחרון סוגר את הסרטון", "והמשפט")]

@pytest.mark.skipif(not _has_heb(), reason="tesseract with Hebrew data not installed")
@pytest.mark.parametrize("i", range(len(CASES)))
def test_emphasis_keeps_hebrew_word_order(tmp_path, i):
    text, emph = CASES[i]
    edl = EditDecisionList(project_id="t", segments=[Segment(source_start=0, source_end=2)],
                           captions=[Caption(start=0.1, end=1.9, text=text, emphasis=emph, animate="pop")])
    ass = build_ass(edl, tmp_path / "c.ass")
    png = tmp_path / "f.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x305070:s=1080x1920:d=2",
                    "-vf", f"ass={ass},crop=1080:420:0:1380,negate,format=gray", "-ss", "1.0",
                    "-frames:v", "1", str(png)], check=True)
    ocr = subprocess.run(["tesseract", str(png), "-", "-l", "heb", "--psm", "6"],
                         capture_output=True, text=True).stdout
    assert " ".join(ocr.split()).replace(".", "") == text
