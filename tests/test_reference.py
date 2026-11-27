from pathlib import Path
from app.reference import analyze_offline, save_recipe, StyleRecipe

SAMPLE = Path(__file__).parent / "sample.mp4"

def test_offline_recipe(tmp_path):
    r = analyze_offline(SAMPLE, "test-style")
    assert r.avg_shot_seconds and r.avg_shot_seconds > 0
    assert r.pacing in ("slow", "medium", "fast")
    assert r.source == "offline"
    p = save_recipe(r, tmp_path)
    loaded = StyleRecipe.parse_raw(p.read_text(encoding="utf-8"))
    assert loaded.name == "test-style"
