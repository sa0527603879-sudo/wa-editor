from pathlib import Path
from app.library import Library

def test_manifest_loads_and_picks():
    lib = Library(Path(__file__).parent.parent / "library")
    m = lib.pick_music(["background"])
    assert m and m.type == "music"
    s = lib.pick_sfx("whoosh")
    assert s and s.type == "sfx"
    assert "license" in m.model_fields
