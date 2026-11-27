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
