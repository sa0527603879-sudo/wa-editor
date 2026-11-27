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

def test_no_music_unless_requested(tmp_path):
    from pathlib import Path
    lib = Library(Path(__file__).parent.parent / "library")
    edl = _offline_plan("p2", 10.0, Transcript(language="he", segments=[]), "תחתוך ל-5 השניות הראשונות", lib)
    assert edl.audio.music_id is None

def test_music_when_requested(tmp_path):
    from pathlib import Path
    lib = Library(Path(__file__).parent.parent / "library")
    edl = _offline_plan("p3", 10.0, Transcript(language="he", segments=[]), "תוסיף מוזיקה", lib)
    assert edl.audio.music_id

def test_unsupported_instruction_raises():
    from app.planner import _instruction_supported, UnsupportedInstruction, plan
    assert _instruction_supported("תחתוך ל-5 השניות הראשונות")
    assert _instruction_supported("תוסיף כתוביות")
    assert not _instruction_supported("תעשה זום על הפנים")
    import pytest
    with pytest.raises(UnsupportedInstruction):
        plan("p4", 10.0, Transcript(language="he", segments=[]), "תעשה זום על הפנים", None)
