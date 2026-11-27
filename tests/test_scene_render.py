import json, subprocess, shutil, pytest
from app.captions_anim import render
pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="no ffmpeg")
def test_render_part_and_join(tmp_path):
    words = [{"w": "בום,", "s": 0.2, "e": 0.5}, {"w": "עמוד.", "s": 0.6, "e": 0.9}, {"w": "לאט.", "s": 1.0, "e": 1.3}, {"w": "ואמר,", "s": 1.4, "e": 1.7}]
    spec = {"scene": "story", "anchors": {"bump": {"word": "בום"}, "fall_end": {"word": "עמוד"}, "rise_end": {"word": "לאט"}, "bow": {"word": "ואמר"}}}
    (tmp_path / "w.json").write_text(json.dumps(words)); (tmp_path / "s.json").write_text(json.dumps(spec))
    wav = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lanavfi" if False else "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "0.5", str(wav)], check=True)
    render.render_part(str(tmp_path / "w.json"), str(tmp_path / "s.json"), 2.0, 0, 15, str(tmp_path / "p.mp4"))
    render.join(str(tmp_path / "o.mp4"), str(wav), [str(tmp_path / "p.mp4")])
    assert (tmp_path / "o.mp4").stat().st_size > 1000

def test_render_video_parallel(tmp_path):
    words = [{"w": "בום,", "s": 0.2, "e": 0.5}, {"w": "עמוד.", "s": 0.6, "e": 0.9}, {"w": "לאט.", "s": 1.0, "e": 1.3}, {"w": "ואמר,", "s": 1.4, "e": 1.7}]
    spec = {"scene": "story", "anchors": {"bump": {"word": "בום"}, "fall_end": {"word": "עמוד"}, "rise_end": {"word": "לאט"}, "bow": {"word": "ואמר"}}}
    (tmp_path / "w.json").write_text(json.dumps(words)); (tmp_path / "s.json").write_text(json.dumps(spec))
    wav = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "2", str(wav)], check=True)
    render.render_video(str(tmp_path / "w.json"), str(tmp_path / "s.json"), str(wav), str(tmp_path / "o.mp4"), 2.0, workers=2, chunk=20)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(tmp_path / "o.mp4")], capture_output=True, text=True).stdout
    assert 1.8 < float(out) < 2.2
