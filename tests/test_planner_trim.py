from app.planner import _parse_trim_seconds, _offline_plan
from app.transcribe import Transcript
from app.library import Library

def test_trim_seconds_hebrew():
    assert _parse_trim_seconds("תחתוך ל-5 השניות הראשונות", 10.0) == 5.0
    assert _parse_trim_seconds("תוסיף מוזיקה", 10.0) is None

def test_offline_plan_honors_trim(tmp_path):
    from pathlib import Path
    lib = Library(Path(__file__).parent.parent / "library")
    edl = _offline_plan("p1", 10.0, Transcript(language="he", segments=[]), "תחתוך ל-5 השניות הראשונות", lib)
    assert edl.segments[0].source_start == 0.0
    assert abs(edl.segments[0].source_end - 5.0) < 0.01
