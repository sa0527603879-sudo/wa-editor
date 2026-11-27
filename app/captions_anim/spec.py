"""Scene spec: the JSON a planner (Claude/Gemini, or the offline fallback) emits, validated here.
Anchors name words from the narration; times come from word timestamps, never from the model."""
import json
EVENTS = ("bump", "fall_end", "rise_end", "bow", "walk2")
ORDER = ("bump", "fall_end", "rise_end", "bow", "walk2")

class SpecError(ValueError): pass

def _find(words, anchor, after):
    key = anchor.strip(" ,.!?")
    for w in words:
        if w["s"] >= after and w["w"].strip(" ,.!?") == key:
            return w
    raise SpecError(f"anchor word not found after {after:.2f}s: {anchor}")

ICONS = ("bars", "star", "heart", "arrow", "clock")

def _resolve_kinetic(spec, words, duration):
    beats, last = [], 0.0
    for b in spec.get("beats", []):
        if b.get("icon") not in ICONS: raise SpecError(f"unknown icon {b.get('icon')}")
        w = _find(words, str(b["word"]), last)
        beats.append({"t": round(w["s"] + float(b.get("offset", 0)), 3), "icon": b["icon"]}); last = w["s"]
    if not beats: raise SpecError("no beats")
    return {"end": duration, "beats": beats}

def resolve(spec, words, duration):
    """spec: {"scene":"story","palette":{...}?,"anchors":{"bump":{"word":"בום","at":"start"|"end","offset":0.0}, ...}}"""
    if isinstance(spec, dict) and spec.get("scene") == "kinetic":
        return _resolve_kinetic(spec, words, duration)
    if not isinstance(spec, dict) or spec.get("scene") != "story":
        raise SpecError("unsupported scene")
    T, last = {"end": duration}, 0.0
    for ev in ORDER:
        a = spec.get("anchors", {}).get(ev)
        if a is None:
            if ev == "walk2": continue
            raise SpecError(f"missing anchor {ev}")
        w = _find(words, str(a["word"]), last)
        t = (w["s"] if a.get("at", "start") == "start" else w["e"]) + float(a.get("offset", 0))
        if t < last: raise SpecError(f"anchor {ev} out of order")
        T[ev] = round(t, 3); last = t
    return T

def parse(text):
    try: return json.loads(text)
    except Exception as e: raise SpecError(f"bad json: {e}")
