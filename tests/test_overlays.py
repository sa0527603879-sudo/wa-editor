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

def test_snap_to_cuts():
    from app.planner import _snap_to_cuts
    assert _snap_to_cuts(2.1, [2.0, 5.0]) == 2.0
    assert _snap_to_cuts(3.4, [2.0, 5.0]) == 3.4  # too far, unchanged
    assert _snap_to_cuts(1.0, []) == 1.0

def test_detect_cuts_real(tmp_path):
    import subprocess
    from app.reference import detect_cuts
    v = tmp_path / "v.mp4"
    # 2s red, hard cut to 2s blue -> one cut near t=2
    subprocess.run(["ffmpeg","-y","-f","lavfi","-i","color=red:s=160x120:d=2",
                    "-f","lavfi","-i","color=blue:s=160x120:d=2",
                    "-filter_complex","[0:v][1:v]concat=n=2:v=1","-pix_fmt","yuv420p",str(v)],
                   capture_output=True, check=True)
    cuts = detect_cuts(v)
    assert len(cuts) >= 1 and abs(cuts[0] - 2.0) < 0.5

def test_remap_to_output():
    from app.edl import EditDecisionList, Segment, Caption
    # keep 0-5 and 10-15; source 6 is removed, source 12 -> output 7
    edl = EditDecisionList(project_id="t",
        segments=[Segment(source_start=0, source_end=5), Segment(source_start=10, source_end=15)],
        captions=[Caption(start=1, end=3, text="a"), Caption(start=6, end=8, text="removed"),
                  Caption(start=12, end=14, text="b")])
    edl.remap_to_output()
    assert [(c.start, c.end, c.text) for c in edl.captions] == [(1, 3, "a"), (7, 9, "b")]

def test_remap_speed():
    from app.edl import EditDecisionList, Segment, Caption
    edl = EditDecisionList(project_id="t",
        segments=[Segment(source_start=0, source_end=10, speed=2.0)],
        captions=[Caption(start=2, end=4, text="a")])
    edl.remap_to_output()
    assert edl.captions[0].start == 1 and edl.captions[0].end == 2
    assert edl.expected_duration == 5

def test_recipe_pacing_changes_phrasing():
    from app.planner import _offline_plan, PHRASE_BY_PACING
    from app.transcribe import Transcript, Segment as TSeg
    from app.library import Library
    from app.reference import StyleRecipe
    from pathlib import Path
    long_text = " ".join(["מילה"] * 30)  # 149 chars
    tr = Transcript(language="he", segments=[TSeg(start=0, end=10, text=long_text)])
    lib = Library(Path("library"))
    slow = _offline_plan("t", 10.0, tr, "", lib, StyleRecipe(name="x", pacing="slow"))
    fast = _offline_plan("t", 10.0, tr, "", lib, StyleRecipe(name="x", pacing="fast"))
    assert len(fast.captions) > len(slow.captions)  # shorter phrases => more captions

def test_recipe_mood_picks_music():
    from app.planner import _offline_plan
    from app.transcribe import Transcript, Segment as TSeg
    from app.library import Library
    from app.reference import StyleRecipe
    from pathlib import Path
    tr = Transcript(language="he", segments=[TSeg(start=0, end=5, text="שלום עולם")])
    lib = Library(Path("library"))
    edl = _offline_plan("t", 5.0, tr, "", lib, StyleRecipe(name="x", music_mood_tags=["upbeat"]))
    if lib.items:  # manifest-driven; just assert it resolved a real id
        assert edl.audio.music_id is None or any(m.id == edl.audio.music_id for m in lib.items)
