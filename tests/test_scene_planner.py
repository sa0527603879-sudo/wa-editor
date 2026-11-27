from app.captions_anim import planner, spec
def test_offline_plan_resolves_against_script_words():
    script = "העסק שלך גדל כל חודש. הזמן הוא הכסף שלך. תתחיל היום!"
    sp = planner.plan_offline("סרטון קצר על עסק", script)
    words, t = [], 0.0
    for w in script.split():
        words.append({"w": w, "s": t, "e": t + 0.3}); t += 0.35
    T = spec.resolve(sp, words, t)
    assert [b["icon"] for b in T["beats"]][0] == "bars" and len(T["beats"]) == 3
