"""Model planner: request + script -> scene spec JSON. The model only chooses scene, palette and which
script words trigger which icon/event; it never sets times, text or captions. Output is validated against the
script's own words and spec.resolve rules; invalid output falls back to the offline planner.
Paid use is fail-closed: claude_transport() requires CLAUDE_SPEND_APPROVED=1 and consumes a per-run claim
(app.claim.take) BEFORE the network call. Nothing here runs unless something calls it."""
import json, os, re
from . import planner as offline, spec as SP

SYSTEM = (
    "You design a short vertical animation for a Hebrew narration. Reply with ONE JSON object only, no prose.\n"
    'Scene "kinetic": {"scene":"kinetic","palette":{"top":[r,g,b],"bot":[r,g,b]},"beats":[{"word":W,"icon":I}]}\n'
    "icons: bars, star, heart, arrow, clock. W must be a word that appears verbatim in the script, in script order.\n"
    'Scene "story": {"scene":"story","anchors":{"bump":{"word":W},"fall_end":{"word":W,"at":"end"},'
    '"rise_end":{"word":W,"at":"end"},"bow":{"word":W},"walk2":{"word":W}}} (anchors in script order; walk2 optional).\n'
    'Scene "journey" (preferred for stories): {"scene":"journey","setting":S,"character":C,"beats":[{"word":W,"action":A}]}\n'
    "setting: dawn, day, night, dusk, sea. character: bird, fox, cat. action: walk, run, jump, surprise, wave, happy, sad.\n"
    "Choose the scene and icons that fit the meaning of the script. Do not invent words. Do not output times.")

def _script_words(script):
    return [{"w": w, "s": float(i), "e": float(i) + 0.5} for i, w in enumerate(script.split())]

def validate(spec, script):
    """Raises SpecError unless the spec resolves against the script's own words (synthetic timing)."""
    if isinstance(spec.get("palette"), dict):
        for k, v in spec["palette"].items():
            if k not in ("top", "bot", "a", "b", "ink") or not (isinstance(v, list) and len(v) == 3 and all(isinstance(x, int) and 0 <= x <= 255 for x in v)):
                raise SP.SpecError("bad palette")
            spec["palette"][k] = tuple(v)
    SP.resolve(spec, _script_words(script), len(script.split()) + 1.0)
    return spec

def plan_with_model(request, script, transport):
    """transport(system, user) -> (text, usage). Returns (spec, meta). Falls back offline on any invalid output."""
    user = json.dumps({"request": request, "script": script}, ensure_ascii=False)
    text, usage = transport(SYSTEM, user)
    m = re.search(r"\{.*\}", text or "", re.S)
    meta = {"source": "model", "usage": usage}
    try:
        if not m: raise SP.SpecError("no json")
        return validate(json.loads(m.group(0)), script), meta
    except (SP.SpecError, ValueError, KeyError, TypeError) as e:
        meta.update(source="offline-fallback", model_output_rejected=str(e)[:120])
        return offline.plan_offline(request, script), meta

CREATE_SYSTEM = (
    "You write and design a short original vertical animation (about 20-30 seconds when spoken) in Hebrew. Reply with ONE JSON object only:\n"
    '{"script":"Hebrew narration, 5-8 short sentences, no digits or symbols, each sentence starts with a distinctive word",'
    '"spec":{"scene":"journey","setting":S,"character":C,"beats":[{"word":W,"action":A}]}}\n'
    "setting: dawn, day, night, dusk, sea. character: bird, fox, cat. action: walk, run, jump, surprise, wave, happy, sad.\n"
    "One beat per sentence; W is that sentence's first word, verbatim, in order. Never output times.")

def create_with_model(request, transport):
    """Model writes the narration AND the spec. Returns (script, spec, meta) or (None, None, meta) when invalid
    (the caller must then ask for a script; there is no offline story writer)."""
    text, usage = transport(CREATE_SYSTEM, json.dumps({"request": request}, ensure_ascii=False))
    meta = {"source": "model", "usage": usage}
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        if not m: raise SP.SpecError("no json")
        o = json.loads(m.group(0)); script = str(o["script"]).strip()
        if not (8 <= len(script.split()) <= 120): raise SP.SpecError("script length")
        return script, validate(o["spec"], script), meta
    except (SP.SpecError, ValueError, KeyError, TypeError) as e:
        meta.update(source="rejected", model_output_rejected=str(e)[:120]); return None, None, meta

def claude_transport(api_key, data_dir, model="claude-sonnet-5-5", max_tokens=1024):
    def call(system, user):
        if os.getenv("CLAUDE_SPEND_APPROVED") != "1":
            raise RuntimeError("paid Claude planning is disabled: CLAUDE_SPEND_APPROVED=1 required")
        from app import claim
        claim.take(data_dir)  # consumed before the call; no claim -> RuntimeError
        import httpx
        r = httpx.post("https://api.anthropic.com/v1/messages",
                       headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                       json={"model": model, "max_tokens": max_tokens, "system": system,
                             "messages": [{"role": "user", "content": user}]}, timeout=120)
        r.raise_for_status(); b = r.json()
        return "".join(x.get("text", "") for x in b.get("content", []) if x.get("type") == "text"), b.get("usage")
    return call
