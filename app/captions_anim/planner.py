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

def _has(text, k):
    """Short keys (<=3 letters, e.g. ים, לב) match whole tokens, optionally with one prefix letter, to avoid substring hits."""
    if len(k) > 3: return k in text
    return any(t.strip(" ,.!?") in (k, "ב" + k, "ל" + k, "ה" + k, "ו" + k, "מ" + k) for t in text.split())

def _first(text, table, default):
    for name, keys in table:
        if any(_has(text, k) for k in keys): return name
    return default

def _actions_in(sentence):
    """[(action, token)] in spoken order, max 2 distinct actions per sentence, each anchored on the token that
    contains its keyword; no keyword -> [("walk", first token)]."""
    toks = [t.strip(" ,.!?") for t in sentence.split()]
    out, seen = [], set()
    for t in toks:
        for name, keys in ACTION_KEYS:
            if name not in seen and any(_has(t, k) for k in keys):
                out.append((name, t)); seen.add(name); break
        if len(out) == 2: break
    return out or [("walk", toks[0])]

def _action_and_word(sentence):
    a, w = _actions_in(sentence)[0]; return a, w

def plan_journey(request, script):
    """Narrative scene: actions come from keywords, anchored on the word itself; setting and character from request+script."""
    beats = []
    for s in sentences(script):
        for a, w in _actions_in(s): beats.append({"word": w, "action": a})
    both = request + " " + script
    # request wins over the script (a revision appends the new wish to the request)
    return {"scene": "journey", "setting": _first(request, SETTING_KEYS, None) or _first(both, SETTING_KEYS, "dawn"),
            "character": _first(request, CHAR_KEYS, None) or _first(both, CHAR_KEYS, "bird"), "beats": beats}

_plan_kinetic = plan_offline
def plan_offline(request, script):
    """Business/data scripts (more sentences with icon keywords than narrative actions, no animal) -> kinetic icons;
    everything else (stories) -> journey scene."""
    sents = sentences(script)
    icons = sum(any(_has(x, k) for _, keys in ICON_KEYS for k in keys) for x in sents)
    acts = sum(_action_and_word(x)[0] != "walk" for x in sents)
    animal = _first(request + " " + script, CHAR_KEYS, None) is not None
    if icons > acts and not animal: return _plan_kinetic(request, script)
    return plan_journey(request, script)

_NOUN = {"bird": ("הציפור", "f"), "fox": ("השועל", "m"), "cat": ("החתולה", "f")}
_PLACE = {"dawn": "עם הזריחה", "day": "ביום בהיר", "night": "בלילה שקט", "dusk": "בשעת השקיעה", "sea": "על שפת הים"}
_OBST = {"dawn": "גבעה גבוהה", "day": "גדר קטנה", "night": "נחל מנצנץ", "dusk": "אבן גדולה", "sea": "גל גדול"}
_SEE = {"dawn": "אור זהוב", "day": "פרפר צבעוני", "night": "כוכב נופל", "dusk": "ענן ורוד", "sea": "ספינה רחוקה"}
_VERB = {"m": dict(wake="התעורר", saw="ראה", jump="קפץ", glad="שמח", sad="עצוב"), "f": dict(wake="התעוררה", saw="ראתה", jump="קפצה", glad="שמחה", sad="עצובה")}

def write_story_offline(request):
    """Fallback story writer for a short request with no script: five short sentences from character/setting words
    (template only, not a creative writer; a model writer is create_with_model). Every sentence carries an action
    keyword so plan_journey anchors it."""
    ch = _first(request, CHAR_KEYS, "bird"); st = _first(request, SETTING_KEYS, "dawn")
    noun, g = _NOUN[ch]; v = _VERB[g]
    return " ".join([
        f"{noun} {v['wake']} {_PLACE[st]}.",
        f"פתאום {noun} {v['saw']} {_SEE[st]}.",
        f"{noun} {v['jump']} מעל {_OBST[st]}.",
        f"אחר כך {noun} הייתה {v['glad']} מאוד." if g == "f" else f"אחר כך {noun} היה {v['glad']} מאוד.",
        "שלום לכולם ולהתראות."])


def write_dialogue_offline(request):
    """Duet template: a man asks, a woman answers (labels 'גבר:'/'אישה:' steer the two voices). Each line keeps an action keyword."""
    ch = _first(request, CHAR_KEYS, "bird"); st = _first(request, SETTING_KEYS, "dawn")
    noun, g = _NOUN[ch]; v = _VERB[g]
    return "\n".join([
        f"גבר: מה קרה כש{noun} {v['wake']} {_PLACE[st]}?",
        f"אישה: פתאום {noun} {v['saw']} {_SEE[st]}.",
        "גבר: ומה עשתה אחר כך?" if g == "f" else "גבר: ומה עשה אחר כך?",
        f"אישה: {noun} {v['jump']} מעל {_OBST[st]}.",
        "גבר: שלום לכולם ולהתראות."])
