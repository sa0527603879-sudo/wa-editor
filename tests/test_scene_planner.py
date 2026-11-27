from app.captions_anim import planner, spec
def test_offline_plan_resolves_against_script_words():
    script = "העסק שלך גדל כל חודש. הזמן הוא הכסף שלך. תתחיל היום!"
    sp = planner.plan_offline("סרטון קצר על עסק", script)
    words, t = [], 0.0
    for w in script.split():
        words.append({"w": w, "s": t, "e": t + 0.3}); t += 0.35
    T = spec.resolve(sp, words, t)
    assert [b["icon"] for b in T["beats"]][0] == "bars" and len(T["beats"]) == 3

def test_align_report_flags_mispronounced_word():
    from app.captions_anim import words as C
    asr = [{"w": "העיגול", "s": 0, "e": 1}, {"w": "הצהור", "s": 1, "e": 2}, {"w": "חשב", "s": 2, "e": 3}]
    r = C.align_report(asr, "העיגול הצהוב חשב")
    assert not r["ok"] and r["mismatches"][0]["script"] == "הצהוב" and r["mismatches"][0]["heard"] == "הצהור"
def test_align_report_ok():
    from app.captions_anim import words as C
    asr = [{"w": "שלום,", "s": 0, "e": 1}, {"w": "עולם.", "s": 1, "e": 2}]
    assert C.align_report(asr, "שלום עולם")["ok"]
