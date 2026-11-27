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

def test_captions_only_preserves_full_duration(tmp_path):
    from pathlib import Path
    from app.transcribe import Segment as TSeg
    lib = Library(Path(__file__).parent.parent / "library")
    tr = Transcript(language="he", segments=[TSeg(start=1.0, end=3.0, text="משפט אחד"), TSeg(start=10.0, end=12.0, text="משפט שני")])
    edl = _offline_plan("p5", 14.8, tr, "תוסיף כתוביות", lib)
    assert edl.segments[0].source_start == 0.0
    assert abs(edl.segments[0].source_end - 14.8) < 0.01
    assert len(edl.captions) >= 2

def test_trim_still_shortens(tmp_path):
    from pathlib import Path
    lib = Library(Path(__file__).parent.parent / "library")
    edl = _offline_plan("p6", 14.8, Transcript(language="he", segments=[]), "תחתוך ל-5 השניות הראשונות", lib)
    assert abs(edl.segments[0].source_end - 5.0) < 0.01

def test_trim_past_last_speech_region_ok(tmp_path):
    from pathlib import Path
    from app.transcribe import Segment as TSeg
    lib = Library(Path(__file__).parent.parent / "library")
    tr = Transcript(language="he", segments=[TSeg(start=1.0, end=3.0, text="א"), TSeg(start=10.0, end=12.0, text="ב")])
    edl = _offline_plan("p7", 14.8, tr, "תחתוך ל-5 השניות הראשונות", lib)
    assert all(seg.source_end > seg.source_start for seg in edl.segments)
    assert max(seg.source_end for seg in edl.segments) <= 5.0
