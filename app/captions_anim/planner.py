"""Planner: request text -> narration script + scene spec. Offline templates here; a model planner
(Claude/Gemini, only inside approved caps) must return the same JSON shape and pass spec.resolve."""
import re
ICON_KEYS = (("heart", ("אהבה", "לב", "חברים", "משפחה")), ("clock", ("זמן", "שעה", "דקות", "מהר", "יום")),
             ("bars", ("צמיחה", "כסף", "רווח", "עסק", "מכירות", "גדל")), ("arrow", ("עלייה", "למעלה", "התקדם", "שיפור", "יותר")))
PALETTES = {"warm": {"top": (60, 20, 40), "bot": (200, 90, 60)}, "cool": {"top": (20, 30, 70), "bot": (90, 40, 130)}}

def sentences(script):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", script.strip()) if s.strip()]

def plan_offline(request, script):
    """script: the narration text (supplied or drafted elsewhere). Spec words are taken from the script itself,
    so anchors always exist in the narration."""
    beats = []
    for s in sentences(script):
        icon = "star"
        for name, keys in ICON_KEYS:
            if any(k in s for k in keys): icon = name; break
        first = s.split()[0].strip(" ,.!?")
        beats.append({"word": first, "icon": icon})
    pal = "warm" if any(k in request for k in ("חם", "שקיעה", "אש")) else "cool"
    return {"scene": "kinetic", "palette": PALETTES[pal], "beats": beats}


ACTION_KEYS = (("surprise", ("פתאום", "הפתעה", "בום", "מה זה", "הופתע", "נבהל")), ("jump", ("קפץ", "קפצה", "זינק", "קפיצה")),
               ("happy", ("שמח", "שמחה", "ניצחון", "הצלחה", "חגג", "אושר", "מהמם")), ("sad", ("עצוב", "בכה", "בוכה", "גשם", "נפל", "כאב", "בדידות")),
               ("wave", ("שלום", "היי", "נפרד", "ברכה", "ברוכים")), ("run", ("רץ", "רצה", "מהר", "מרוץ", "ברח")))
SETTING_KEYS = (("night", ("לילה", "ירח", "כוכבים", "חושך")), ("sea", ("ים", "חוף", "גלים", "ספינה")), ("dusk", ("שקיעה", "ערב")), ("day", ("יום", "שמש", "צהריים")))
CHAR_KEYS = (("fox", ("שועל",)), ("cat", ("חתול", "חתולה")))

def _first(text, table, default):
    for name, keys in table:
        if any(k in text for k in keys): return name
    return default

def _action_and_word(sentence):
    """(action, anchor word): the action comes from the first matching keyword and is anchored on the sentence token
    that contains it (so it fires when the word is spoken); default walk anchors on the first word."""
    toks = [t.strip(" ,.!?") for t in sentence.split()]
    best = None
    for name, keys in ACTION_KEYS:
        for i, t in enumerate(toks):
            if any(k in t for k in keys) and (best is None or i < best[0]): best = (i, name)
    return (best[1], toks[best[0]]) if best else ("walk", toks[0])

def plan_journey(request, script):
    """Narrative scene: each sentence maps to an action from its words, anchored on the keyword token; setting and
    character come from request+script."""
    beats = []
    for s in sentences(script):
        a, w = _action_and_word(s); beats.append({"word": w, "action": a})
    text = request + " " + script
    return {"scene": "journey", "setting": _first(text, SETTING_KEYS, "dawn"), "character": _first(text, CHAR_KEYS, "bird"), "beats": beats}

_plan_kinetic = plan_offline
def plan_offline(request, script):
    """Business/data scripts (icon keywords) -> kinetic icons; everything else -> narrative journey scene."""
    if any(k in script for _, keys in ICON_KEYS for k in keys): return _plan_kinetic(request, script)
    return plan_journey(request, script)
