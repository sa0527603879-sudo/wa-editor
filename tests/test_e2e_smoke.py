"""End-to-end: synthetic sample + fake Hebrew transcript -> offline plan ->
render -> QC. Proves the full chain without API keys or user footage."""
import subprocess
from pathlib import Path
import pytest
from app.pipeline import run_edit
from app.transcribe import Transcript, Segment

SAMPLE = Path(__file__).parent / "sample.mp4"

@pytest.mark.skipif(not SAMPLE.exists(), reason="run scripts/make_sample.py first")
def test_full_pipeline_offline(tmp_path):
    tr = Transcript(language="he", segments=[
        Segment(start=0.2, end=2.4, text="זה משפט ראשון בעברית לבדיקה."),
        Segment(start=2.6, end=5.0, text="וזה משפט שני, קצת יותר ארוך, עם פסיק."),
        Segment(start=5.2, end=8.5, text="והמשפט האחרון סוגר את הסרטון."),
    ])
    result = run_edit(SAMPLE, "ערוך עם כתוביות", tmp_path, transcript_override=tr)
    assert result["qc_passed"], f"QC failed: {result['failures']}"
    out = Path(result["output"])
    assert out.exists() and out.stat().st_size > 100_000
    # caption-only instruction preserves full length: no silent dead-air trim
    # (auto-cut only on explicit trim/dead-air request - see test_planner_trim.py)
    assert abs(result["qc"]["duration"] - 10.0) < 0.6
    # extract a mid-caption frame for visual RTL inspection
    frame = tmp_path / "frame.png"
    subprocess.run(["ffmpeg", "-y", "-ss", "3.5", "-i", str(out), "-frames:v", "1", str(frame)],
                   check=True, capture_output=True)
    assert frame.exists() and frame.stat().st_size > 10_000
