import pytest
from app.captions_anim import spec as SP, planner, planner_claude as pc, journey, tts

W = [{"w": x, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, x in enumerate("פתאום הופיע שועל קטן הוא קפץ אחר כך שמח".split())]

def test_journey_resolve_orders_and_times_from_words():
    T = SP.resolve({"scene": "journey", "setting": "night", "character": "fox", "beats": [{"word": "פתאום", "action": "surprise"}, {"word": "קפץ", "action": "jump"}]}, W, 6)
    assert T["beats"][0] == {"t": 0.0, "action": "surprise"} and T["beats"][1]["t"] == 2.5 and T["setting"] == "night"

@pytest.mark.parametrize("bad", [{"setting": "moon"}, {"character": "dog"}, {"beats": [{"word": "פתאום", "action": "fly"}]}, {"beats": [{"word": "לא_קיים", "action": "walk"}]}, {"beats": []}])
def test_journey_rejects_bad(bad):
    s = {"scene": "journey", "beats": [{"word": "פתאום", "action": "walk"}]}; s.update(bad)
    with pytest.raises(SP.SpecError): SP.resolve(s, W, 6)

def test_offline_planner_routes_scenes():
    assert planner.plan_offline("x", "פתאום הופיע שועל בלילה. הוא קפץ.")["scene"] == "journey"
    assert planner.plan_offline("x", "המכירות גדלו השנה.")["scene"] == "kinetic"
    p = planner.plan_offline("x", "פתאום הופיע שועל בלילה. הוא קפץ.")
    assert (p["character"], p["setting"], [b["action"] for b in p["beats"]]) == ("fox", "night", ["surprise", "jump"]) and [b["word"] for b in p["beats"]] == ["פתאום", "קפץ"]

def test_create_with_model_valid_and_rejected():
    sc = "פתאום הופיע שועל קטן בלילה. הוא קפץ מעל הנחל."
    ok = lambda s, u: ('{"script":"%s","spec":{"scene":"journey","beats":[{"word":"פתאום","action":"surprise"},{"word":"הוא","action":"jump"}]}}' % sc, {})
    script, spec, meta = pc.create_with_model("x", ok); assert script == sc and spec["scene"] == "journey"
    bad = lambda s, u: ('{"script":"%s","spec":{"scene":"journey","beats":[{"word":"אין","action":"jump"}]}}' % sc, {})
    assert pc.create_with_model("x", bad)[0] is None
    assert pc.create_with_model("x", lambda s, u: ("no json", {}))[0] is None

def test_journey_frames_render_and_differ():
    T = {"end": 8, "setting": "day", "character": "cat", "beats": [{"t": 1, "action": "surprise"}, {"t": 3, "action": "sad"}]}
    a = journey.frame(0.2, {"t": T}); b = journey.frame(1.2, {"t": T}); c = journey.frame(3.5, {"t": T})
    assert a.size == (1080, 1920) and a.tobytes() != b.tobytes() != c.tobytes()

def test_tts_unknown_engine():
    with pytest.raises(ValueError): tts.synth("bogus", "x", "/tmp/x.wav")

def test_caption_groups_never_overlap():
    from app.captions_anim import words as C
    ws = [{"w": w, "s": s, "e": e} for w, s, e in [("אחר", 7.0, 7.3), ("כך", 7.3, 7.56), ("נפל", 7.56, 7.86), ("גשם,", 7.86, 8.36), ("והשועל", 9.0, 9.4)]]
    g = C.group_words(ws)
    for t in [x / 30 for x in range(200, 290)]:
        live = [i for i, gr in enumerate(g) if gr[0]["s"] <= t and not (len(g) > i + 1 and t >= g[i + 1][0]["s"]) and t <= max(gr[-1]["e"], gr[0]["s"] + C.MIN_HOLD) + 0.10]
        assert len(live) <= 1, (t, live)

def test_auto_story_and_parse():
    from app import anim_bot as ab
    assert ab.parse("אנימציה: סיפור על שועל בלילה") == ("סיפור על שועל בלילה", None)
    assert ab.parse("אנימציה: x\nתסריט: y z") == ("x", "y z")
    sc = planner.write_story_offline("סיפור על חתולה בים")
    acts = [b["action"] for b in planner.plan_offline("סיפור על חתולה בים", sc)["beats"]]
    assert acts == ["walk", "surprise", "jump", "happy", "wave"]
    for req in ("שועל בלילה", "ציפור ביום", "משהו"):
        s = planner.write_story_offline(req); assert len(s.split()) >= 15 and planner.plan_offline(req, s)["scene"] == "journey"

def test_revision_parse_and_apply(tmp_path):
    from app import anim_bot as ab
    assert ab.parse("תיקון: תחליף לחתול בלילה") == ("REVISE:תחליף לחתול בלילה", None)
    last = {"request": "ציפור ביום", "script": "הציפור קפצה.", "voice": None}
    r, s, v = ab.apply_revision("קול נשי, חתולה בלילה", last)
    assert v == "female" and "חתולה" in r and "בלילה" in r and "ציפור" in r and s == last["script"]
    assert ab.apply_revision("קול גברי תסריט: שועל רץ מהר", last)[1:] == ("שועל רץ מהר", "male")
    p = planner.plan_journey(r, s); assert p["character"] == "cat" and p["setting"] == "night"
