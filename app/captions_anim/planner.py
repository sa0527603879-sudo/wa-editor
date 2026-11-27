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
