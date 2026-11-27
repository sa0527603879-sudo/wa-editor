import json, pytest
from app.captions_anim import planner_claude as P
SCRIPT = "העסק שלך גדל כל חודש. הזמן הוא הכסף שלך. תתחיל היום."
def stub(text): return lambda s, u: (text, {"input_tokens": 10, "output_tokens": 20})
def test_valid_model_spec_accepted():
    out = json.dumps({"scene": "kinetic", "palette": {"top": [10, 20, 30], "bot": [90, 40, 130]},
                      "beats": [{"word": "העסק", "icon": "bars"}, {"word": "תתחיל", "icon": "arrow"}]})
    spec, meta = P.plan_with_model("x", SCRIPT, stub("הנה: " + out))
    assert meta["source"] == "model" and spec["beats"][1]["icon"] == "arrow"
def test_invented_word_falls_back_offline():
    out = json.dumps({"scene": "kinetic", "beats": [{"word": "בלבלה", "icon": "star"}]})
    spec, meta = P.plan_with_model("x", SCRIPT, stub(out))
    assert meta["source"] == "offline-fallback" and spec["scene"] == "kinetic"
def test_garbage_and_bad_icon_fall_back():
    assert P.plan_with_model("x", SCRIPT, stub("nope"))[1]["source"] == "offline-fallback"
    bad = json.dumps({"scene": "kinetic", "beats": [{"word": "העסק", "icon": "skull"}]})
    assert P.plan_with_model("x", SCRIPT, stub(bad))[1]["source"] == "offline-fallback"
def test_paid_transport_fails_closed(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_SPEND_APPROVED", raising=False)
    with pytest.raises(RuntimeError): P.claude_transport("k", tmp_path)("s", "u")
    monkeypatch.setenv("CLAUDE_SPEND_APPROVED", "1")
    with pytest.raises(RuntimeError): P.claude_transport("k", tmp_path)("s", "u")  # no claim -> no call
