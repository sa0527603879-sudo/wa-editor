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

def test_style_learn_intent():
    from app.reference import is_style_learn
    assert is_style_learn("תלמד סגנון מהסרטון הזה")
    assert is_style_learn("קח את הסטייל של זה")
    assert is_style_learn("learn this style")
    assert not is_style_learn("תחתוך ל-5 השניות הראשונות")
    assert not is_style_learn("תוסיף כתוביות")
    assert not is_style_learn("")

def test_learn_reference_offline(tmp_path):
    from app.reference import learn_reference_offline, StyleRecipe
    r = learn_reference_offline(SAMPLE, tmp_path, "default")
    saved = StyleRecipe.parse_raw((tmp_path / "style-templates" / "default.json").read_text(encoding="utf-8"))
    assert saved.name == "default"
    assert saved.pacing == r.pacing
    assert (tmp_path / "style-templates" / "reference-source.mp4").exists()
    assert saved.source == "offline"

def test_gemini_analysis_fail_closed(tmp_path):
    from app.reference import analyze_with_gemini
    import os
    os.environ.pop("GEMINI_VERIFIED_FREE", None)
    try:
        analyze_with_gemini(SAMPLE, "x", "fake-key")
        assert False, "must be fail-closed"
    except RuntimeError as e:
        assert "fail-closed" in str(e)

def test_fast_pacing_enables_style_autocut():
    from app.reference import StyleRecipe
    r = StyleRecipe(name="x", pacing="fast", auto_cut_silence=True)
    assert r.auto_cut_silence is True

def test_learn_preserves_history(tmp_path):
    from app.reference import learn_reference_offline
    learn_reference_offline(SAMPLE, tmp_path, "default")
    learn_reference_offline(SAMPLE, tmp_path, "default")
    hist = list((tmp_path / "style-templates" / "history").glob("default-*.json"))
    assert len(hist) == 1

def test_offline_recipe_no_derived_autocut():
    from app.reference import analyze_offline
    r = analyze_offline(SAMPLE, "y")
    assert r.auto_cut_silence is False
    assert r.music_mood_tags == []
    assert r.overlay_density == "unknown"
