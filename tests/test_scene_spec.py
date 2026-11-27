import json, pytest
from app.captions_anim import spec as S
W = [{"w": "בום,", "s": 8.5, "e": 9.0}, {"w": "עמוד.", "s": 9.64, "e": 10.0}, {"w": "התגלגל,", "s": 10.88, "e": 11.66},
     {"w": "לאט.", "s": 13.22, "e": 13.58}, {"w": "ואמר,", "s": 14.9, "e": 15.26}]
SPEC = {"scene": "story", "anchors": {"bump": {"word": "בום"}, "fall_end": {"word": "התגלגל", "at": "end"},
        "rise_end": {"word": "לאט", "at": "end"}, "bow": {"word": "ואמר"}}}
def test_resolve_from_word_times():
    T = S.resolve(SPEC, W, 23.9)
    assert T["bump"] == 8.5 and T["fall_end"] == 11.66 and T["rise_end"] == 13.58 and T["bow"] == 14.9
def test_missing_word_rejected():
    bad = json.loads(json.dumps(SPEC)); bad["anchors"]["bump"]["word"] = "אין"
    with pytest.raises(S.SpecError): S.resolve(bad, W, 23.9)
def test_unsupported_scene_rejected():
    with pytest.raises(S.SpecError): S.resolve({"scene": "x"}, W, 1)

def test_kinetic_resolve():
    spec = {"scene": "kinetic", "beats": [{"word": "בום", "icon": "star"}, {"word": "לאט", "icon": "bars"}]}
    T = S.resolve(spec, W, 20)
    assert [b["icon"] for b in T["beats"]] == ["star", "bars"] and T["beats"][0]["t"] == 8.5
def test_kinetic_bad_icon():
    with pytest.raises(S.SpecError): S.resolve({"scene": "kinetic", "beats": [{"word": "בום", "icon": "x"}]}, W, 20)
