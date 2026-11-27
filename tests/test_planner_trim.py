from app.planner import _parse_trim_seconds, _offline_plan, _instruction_supported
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

def _mk(tmp, instruction, dur=14.8, segs=None):
    from pathlib import Path
    from app.transcribe import Segment as TSeg
    lib = Library(Path(__file__).parent.parent / "library")
    tr = Transcript(language="he", segments=[TSeg(start=a, end=b, text=t) for a, b, t in (segs or [])])
    return _offline_plan("gx", dur, tr, instruction, lib)

def test_range_selection(tmp_path):
    edl = _mk(tmp_path, "תחתוך מהשנייה 2 עד 6")
    assert [(s.source_start, s.source_end) for s in edl.segments] == [(2.0, 6.0)]

def test_last_n_seconds(tmp_path):
    edl = _mk(tmp_path, "תשאיר את 4 השניות האחרונות")
    assert abs(edl.segments[0].source_start - 10.8) < 0.01 and abs(edl.segments[0].source_end - 14.8) < 0.01

def test_compound_trim_and_captions(tmp_path):
    edl = _mk(tmp_path, "תחתוך ל-10 השניות הראשונות, תוסיף כתוביות", segs=[(1.0, 3.0, "משפט")])
    assert max(s.source_end for s in edl.segments) <= 10.0
    assert len(edl.captions) >= 1

def test_multi_range_two_clips(tmp_path):
    edl = _mk(tmp_path, "תחתוך מ-2 עד 4 ואז מ-8 עד 10")
    assert [(s.source_start, s.source_end) for s in edl.segments] == [(2.0, 4.0), (8.0, 10.0)]

def test_speed(tmp_path):
    edl = _mk(tmp_path, "תעשה מהירות פי 2")
    assert all(s.speed == 2.0 for s in edl.segments)

def test_first_half(tmp_path):
    edl = _mk(tmp_path, "תשאיר את החצי הראשון")
    assert abs(edl.segments[0].source_end - 7.4) < 0.01

def test_unsupported_clause_rejected(tmp_path):
    assert not _instruction_supported("תוסיף כתוביות, תעשה אפקט מגניב")
    try:
        _mk(tmp_path, "תוסיף כתוביות, תעשה אפקט מגניב")
        assert False, "should raise"
    except Exception:
        pass

def test_supported_compound_accepted(tmp_path):
    assert _instruction_supported("תחתוך ל-10 השניות הראשונות, תוסיף כתוביות, תשים מוזיקה")

def test_partial_caption_clipped_not_dropped(tmp_path):
    edl = _mk(tmp_path, "תחתוך מ-2 עד 4 ואז מ-8 עד 10, תוסיף כתוביות",
              segs=[(1.0, 3.0, "משפט ראשון"), (8.2, 9.5, "משפט שני")])
    assert len(edl.captions) == 2
    # first caption clipped to kept part of speech: output-time starts at 0
    assert abs(edl.captions[0].start - 0.0) < 0.01
    assert abs(edl.captions[0].end - 1.0) < 0.01

class _Recipe:
    pacing = "fast"
    auto_cut_silence = True
    music_mood_tags = []

def test_style_autocut_only_on_explicit_apply(tmp_path):
    from pathlib import Path
    from app.transcribe import Segment as TSeg
    lib = Library(Path(__file__).parent.parent / "library")
    tr = Transcript(language="he", segments=[TSeg(start=1.0, end=3.0, text="א"), TSeg(start=10.0, end=12.0, text="ב")])
    # caption-only with a fast learned recipe: full duration must be preserved
    edl = _offline_plan("s1", 14.8, tr, "תוסיף כתוביות", lib, _Recipe())
    assert abs(edl.segments[0].source_end - 14.8) < 0.01
    # explicit style application: dead-air cut allowed
    edl2 = _offline_plan("s2", 14.8, tr, "ערוך בסגנון שלמדת", lib, _Recipe())
    assert max(s.source_end for s in edl2.segments) < 14.8
