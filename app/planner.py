"""Planner: turns the user's voice instruction + transcript into an EDL.
Claude API when a key is configured; deterministic offline fallback otherwise
so the system is always testable and never dead without a key."""
import json, re
from pathlib import Path
import httpx
from .edl import EditDecisionList, Segment, Caption, Overlay, AudioPlan, SfxPlacement
from .transcribe import Transcript
from .library import Library

PLANNER_SYSTEM = """You are the planning brain of a video editor. Output ONLY a JSON object for this schema:
{segments:[{source_start,source_end,speed?}], captions:[{start,end,text,style?}], overlays:[{start,end,text,position?}], audio:{music_id?,music_gain_db?,sfx:[{sfx_id,at,gain_db?}]}}
Rules: Hebrew captions are phrase-level (a full stable sentence or phrase per caption, never single jumping words). Each caption may carry optional "animate": "pop" and "emphasis": one word copied exactly from that caption text, but ONLY when the user explicitly asked for animated captions or emphasized words; never invent a caption style name (omit style). Overlays are short labels and only when the user asked for on-screen labels/titles; overlay position must be exactly one of top-right, top-left, center, bottom, lower-third. Pick music_id/sfx_id only from the provided library manifest ids. When scene_cuts_seconds are provided, place overlay start times exactly on the nearest cut so graphics enter on scene changes. Never invent text the user did not say. Cut timestamps must stay inside the source duration you are given."""

PHRASE_MAX = 60  # chars per caption phrase; longer segments are split with proportional timing

PHRASE_BY_PACING = {"fast": 40, "medium": 60, "slow": 80}

def _split_segment(start: float, end: float, text: str, phrase_max: int = PHRASE_MAX):
    words = text.split()
    if len(text) <= phrase_max or len(words) < 2:
        return [(start, end, text)]
    chunks, cur = [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > phrase_max:
            chunks.append(cur); cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        chunks.append(cur)
    total = sum(len(c) for c in chunks)
    out, t = [], start
    for c in chunks:
        dt = (end - start) * (len(c) / total)
        out.append((t, t + dt, c)); t += dt
    return out

def _speech_segments(transcript: Transcript, dur: float, pad: float = 0.35, merge_gap: float = 0.8):
    """Cut the source down to padded speech regions, merging near-adjacent ones.
    Dead air between spoken phrases is removed: the first real editorial cut."""
    regions = []
    for s in transcript.segments:
        if not s.text.strip():
            continue
        st, en = max(0.0, s.start - pad), min(dur, s.end + pad)
        if en <= st:
            continue  # speech region entirely past the trim point
        if regions and st - regions[-1][1] <= merge_gap:
            regions[-1][1] = max(regions[-1][1], en)
        else:
            regions.append([st, en])
    return regions

_TRIM_RE = re.compile(r"(?:תחתוך|חתוך|קצץ|תקצץ|קצר|תקצר)?[^\d]{0,25}?(\d+(?:\.\d+)?)\s*(?:השניות|שניות|שנ׳|שנ)")
_TRIM_WORDS = ("תחתוך", "חתוך", "קצץ", "תקצץ", "קצר", "תקצר", "trim", "cut")

def _parse_trim_seconds(instruction: str, dur: float):
    """Deterministic trim: 'תחתוך ל-5 השניות הראשונות', 'קצץ ל-30 שניות', 'trim to 5 seconds'.
    Returns seconds capped to (0, dur], or None when no trim was requested."""
    if not any(w in instruction for w in _TRIM_WORDS):
        return None
    m = _TRIM_RE.search(instruction)
    if not m:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:seconds|secs|s\b)", instruction)
    if not m:
        return None
    secs = float(m.group(1))
    if secs <= 0:
        return None
    return min(secs, dur)

class UnsupportedInstruction(ValueError):
    """The offline planner cannot honor this instruction; the bot must say so
    instead of silently returning a default edit."""

_CAPTION_WORDS = ("כתוביות", "כתובית", "תרגום", "caption", "subtitle")
_MUSIC_WORDS = ("מוזיקה", "מוסיקה", "שיר", "פסקול", "music")
_NO_MUSIC_WORDS = ("בלי מוזיקה", "להסיר מוזיקה", "להוריד מוזיקה", "בלי שיר", "no music")

_ANIM_WORDS = ("כתוביות מונפשות", "כתוביות קינטיות", "אנימציית כתוביות", "אנימציה לכתוביות", "kinetic", "animated caption", "pop-in", "popin")
_ZOOM_WORDS = ("זום", "פאנץ", "punch-in", "punch in", "zoom")

_CLAUSE_SPLIT = re.compile(r"[,.;\n]| ואז | וגם ")
_RANGE_RE = re.compile(r"(?:מהשניי[הה]|מ-|from\s+)\s*(\d+(?:\.\d+)?)\s*(?:עד(?:\s+השנייה)?|ל-?|to)\s*(\d+(?:\.\d+)?)")
_BETWEEN_RE = re.compile(r"בין\s*(?:שנייה\s*)?(\d+(?:\.\d+)?)\s*ל-?\s*(\d+(?:\.\d+)?)")
_LAST_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:השניות|שניות|שנ׳|שנ)\s*האחרונות")
_FIRST_HALF = ("מחצית ראשונה", "החצי הראשון", "חצי ראשון")
_SECOND_HALF = ("מחצית שנייה", "החצי השני", "חצי שני")
_SPEED_RE = re.compile(r"(?:פי|מהירות)\s*(\d+(?:\.\d+)?)|x(\d+(?:\.\d+)?)")
_DEAD_AIR_WORDS = ("שקטים", "דד-אייר", "dead air")
_STYLE_APPLY_WORDS = ("בסגנון", "כמו הסגנון", "הסגנון שלמדת", "בסטייל של", "apply the style")

def _clause_known(cl: str) -> bool:
    """One instruction clause -> at least one deterministic operation?"""
    if any(w in cl for w in _CAPTION_WORDS + _MUSIC_WORDS + _NO_MUSIC_WORDS + _ANIM_WORDS):
        return True
    # centered punch-in only; a targeted zoom ("זום על הפנים") needs face tracking: unsupported
    if any(w in cl.lower() for w in _ZOOM_WORDS) and " על " not in cl:
        return True
    if any(w in cl for w in _DEAD_AIR_WORDS):
        return True
    if any(w in cl for w in _TRIM_WORDS) and _parse_trim_seconds(cl, 10**9):
        return True
    if any(w in cl for w in _TRIM_WORDS) and not re.search(r"\d", cl):
        return True  # bare 'קצר' -> dead-air speech cut
    if _RANGE_RE.search(cl) or _BETWEEN_RE.search(cl) or _LAST_RE.search(cl):
        return True
    if any(w in cl for w in _FIRST_HALF + _SECOND_HALF):
        return True
    if any(w in cl for w in _STYLE_APPLY_WORDS):
        return True
    if _SPEED_RE.search(cl):
        return True
    return False

def _instruction_supported(instruction: str) -> bool:
    t = (instruction or "").strip()
    if not t:
        return True  # no instruction: default captioned pass-through
    clauses = [c.strip() for c in _CLAUSE_SPLIT.split(t) if c.strip()]
    return bool(clauses) and all(_clause_known(c) for c in clauses)

def _offline_plan(project_id: str, source_duration: float, transcript: Transcript, instruction: str,
                  library: Library, recipe=None) -> EditDecisionList:
    dur = max(source_duration, 1.0)
    # multi-clause grammar: explicit kept intervals (range / last-N / halves)
    clauses = [c.strip() for c in _CLAUSE_SPLIT.split(instruction or "") if c.strip()]
    intervals = []
    speed = 1.0
    for cl in clauses:
        m = _RANGE_RE.search(cl) or _BETWEEN_RE.search(cl)
        if m:
            intervals.append((float(m.group(1)), float(m.group(2))))
        m = _LAST_RE.search(cl)
        if m:
            intervals.append((max(0.0, dur - float(m.group(1))), dur))
        if any(w in cl for w in _FIRST_HALF):
            intervals.append((0.0, dur / 2))
        if any(w in cl for w in _SECOND_HALF):
            intervals.append((dur / 2, dur))
        m = _SPEED_RE.search(cl)
        if m:
            speed = float(m.group(1) or m.group(2))
    trim_to = _parse_trim_seconds(instruction, dur)
    if trim_to:
        dur = trim_to
    phrase_max = PHRASE_BY_PACING.get(getattr(recipe, "pacing", "medium"), PHRASE_MAX)
    captions = []
    for s in transcript.segments:
        if not s.text.strip() or s.start >= dur:
            continue  # nothing to caption at/after the trim point
        for st, en, txt in _split_segment(s.start, min(s.end, dur), s.text.strip(), phrase_max):
            captions.append(Caption(start=st, end=en, text=txt))
    deadair_requested = any(w in (instruction or "") for w in _DEAD_AIR_WORDS)
    bare_trim = any(w in (instruction or "") for w in _TRIM_WORDS) and not trim_to and not intervals
    shorten_requested = bool(trim_to) or deadair_requested or bare_trim
    style_apply = any(w in (instruction or "") for w in _STYLE_APPLY_WORDS)
    # learned-style dead-air cutting fires ONLY when the user explicitly asks to
    # apply the learned style — never implicitly on a caption-only/trim request
    style_autocut = bool(getattr(recipe, "auto_cut_silence", False)) and style_apply
    if intervals:
        # explicit kept ranges, clamped/merged; dead-air words intersect them with speech
        spans = sorted((max(0.0, a), min(dur, b)) for a, b in intervals if b > a and a < dur)
        spans = [(a, b) for a, b in spans if b > a]
        merged = []
        for a, b in spans:
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        if deadair_requested or style_autocut:
            speech = _speech_segments(transcript, dur)
            cut = []
            for a, b in merged:
                for sa, sb in speech:
                    lo, hi = max(a, sa), min(b, sb)
                    if hi > lo:
                        cut.append((lo, hi))
            merged = cut
        if not merged:
            merged = [(0.0, dur)]
        segments = [Segment(source_start=a, source_end=b, speed=speed) for a, b in merged]
    elif shorten_requested or style_autocut:
        segments = [Segment(source_start=st, source_end=en, speed=speed) for st, en in _speech_segments(transcript, dur)]
        if not segments:
            segments = [Segment(source_start=0.0, source_end=dur, speed=speed)]
    else:
        # preserve the full source: an isolated captions/music request must not
        # silently shorten the video (same intent-preservation rule as music)
        segments = [Segment(source_start=0.0, source_end=dur, speed=speed)]
    wants_music = any(w in (instruction or "") for w in _MUSIC_WORDS) and not any(w in (instruction or "") for w in _NO_MUSIC_WORDS)
    mood = list(getattr(recipe, "music_mood_tags", None) or [])
    music = None
    if wants_music or (mood and style_apply):
        music = library.pick_music(mood or ["background", "chill"]) or library.pick_music(["background", "chill"])
    audio = AudioPlan(music_id=music.id if music else None)
    return EditDecisionList(project_id=project_id,
                            segments=segments,
                            captions=captions, overlays=[], audio=audio).remap_to_output()

def _snap_to_cuts(t: float, cuts, max_dist: float = 0.75) -> float:
    """Snap a time to the nearest scene cut when one is close; else keep it."""
    if not cuts:
        return t
    best = min(cuts, key=lambda c: abs(c - t))
    return best if abs(best - t) <= max_dist else t

CLAUDE_MAX_OUTPUT_TOKENS = 4096
GEMINI_MAX_OUTPUT_TOKENS = 4096  # includes thinking tokens; the reservation uses this

_OVERLAY_WORDS = ("כותרת", "תווית", "לייבל", "טקסט על המסך", "גרפיקה", "overlay", "title", "label", "תוויות")
_EMPHASIS_WORDS = ("תדגיש", "הדגש", "הדגשה", "emphasi")
_SFX_WORDS = ("אפקט", "אפקטים", "סאונד", "צליל", "sfx", "sound effect")


def _cut_requested(ins: str) -> bool:
    return bool(any(w in ins for w in _TRIM_WORDS + _DEAD_AIR_WORDS + _FIRST_HALF + _SECOND_HALF + _STYLE_APPLY_WORDS)
                or _RANGE_RE.search(ins) or _BETWEEN_RE.search(ins) or _LAST_RE.search(ins) or _SPEED_RE.search(ins))


def enforce_intent(edl, instruction: str, recipe=None, source_duration: float = None):
    """Post-validate model output against the user's instruction: the model may
    not add music or sound effects nobody asked for (nondeterministic drift
    seen in caption-only proofs). Remembered style mood tags count only when this request explicitly applies the style."""
    ins = instruction or ""
    wants_music = any(w in ins for w in _MUSIC_WORDS) and not any(w in ins for w in _NO_MUSIC_WORDS)
    mood = list(getattr(recipe, "music_mood_tags", None) or [])
    style_apply = any(w in ins for w in _STYLE_APPLY_WORDS)
    if not (wants_music or (mood and style_apply)):
        edl.audio.music_id = None
    if not any(w in ins.lower() for w in _SFX_WORDS):
        edl.audio.sfx = []
    # unrequested labels/overlays are model drift, same as unrequested music
    if not any(w in ins.lower() for w in _OVERLAY_WORDS):
        edl.overlays = []
    # emphasis/animation only on request; an emphasis word must literally occur in its caption
    asked_anim = any(w in ins.lower() for w in _ANIM_WORDS + _EMPHASIS_WORDS)
    asked_emph = any(w in ins.lower() for w in _EMPHASIS_WORDS) or any(w in ins.lower() for w in _ANIM_WORDS)
    for c in edl.captions:
        if not asked_anim:
            c.animate = None
        if not asked_emph or (c.emphasis and c.emphasis not in c.text):
            c.emphasis = None
        if c.emphasis and not c.animate:
            c.animate = "pop"
    edl.zooms = [] if not any(w in ins.lower() for w in _ZOOM_WORDS) else edl.zooms
    # caption/music-only requests keep the full source: the model may not trim
    # (seen: 0.3s trailing cut on a caption-only proof)
    if source_duration and not _cut_requested(ins) and any(w in ins for w in _CAPTION_WORDS + _MUSIC_WORDS):
        edl.segments = [Segment(source_start=0.0, source_end=float(source_duration), speed=1.0)]
    return edl


import threading as _threading
_META = _threading.local()  # per-thread side channel: raw model text + dropped items of the last plan()

_POS_ALIASES = {"top": "top-left", "top-center": "top-left", "upper": "top-left", "bottom-center": "bottom",
                "bottom-left": "bottom", "bottom-right": "bottom", "middle": "center",
                "lower third": "lower-third", "lowerthird": "lower-third"}

def _lenient_edl(project_id: str, d: dict):
    """Model output is untrusted data: normalize known aliases, then validate
    item by item. Invalid optional items (a caption, an overlay) are dropped and
    COUNTED, never silently invented; an unusable segment list is a hard error."""
    from pydantic import ValidationError
    from .edl import Caption, Overlay, Zoom, AudioPlan
    d = dict(d); d["project_id"] = project_id
    from .captions import caption_style
    for c in d.get("captions") or []:
        if isinstance(c, dict) and "style" in c and caption_style(c["style"]) != c["style"]:
            c["style"] = caption_style(c["style"])
    for o in d.get("overlays") or []:
        if isinstance(o, dict) and o.get("position") in _POS_ALIASES:
            o["position"] = _POS_ALIASES[o["position"]]
    try:
        return EditDecisionList(**d), []
    except ValidationError:
        pass
    dropped = []
    def keep(items, model, name):
        ok = []
        for it in items or []:
            try:
                m_ = model(**it)
                if name == "segment" and m_.source_end <= m_.source_start:
                    raise ValueError("bad segment")
                ok.append(it)
            except Exception:
                dropped.append(name)
        return ok
    d["segments"] = keep(d.get("segments"), Segment, "segment")
    for key, model in (("captions", Caption), ("overlays", Overlay), ("zooms", Zoom)):
        d[key] = keep(d.get(key), model, key)
    a = d.get("audio") or {}
    try:
        AudioPlan(**a)
    except Exception:
        dropped.append("audio"); a = {}
    d["audio"] = a
    return EditDecisionList(**d), dropped

def plan(project_id: str, source_duration: float, transcript: Transcript, instruction: str,
         library: Library, api_key: str = "", model: str = "claude-sonnet-5-5",
         scene_cuts=None, recipe=None, gemini_key: str = "", gemini_model: str = "gemini-2.5-flash") -> EditDecisionList:
    if not api_key and not gemini_key:
        if not _instruction_supported(instruction):
            raise UnsupportedInstruction(instruction[:120])
        return _offline_plan(project_id, source_duration, transcript, instruction, library, recipe), None
    manifest = json.dumps([{"id": m.id, "type": m.type, "tags": m.tags, "description": m.description}
                           for m in library.items], ensure_ascii=False)
    user_msg = json.dumps({
        "project_id": project_id, "source_duration": source_duration,
        "instruction_from_user": instruction,
        "transcript": [{"start": s.start, "end": s.end, "text": s.text} for s in transcript.segments],
        "scene_cuts_seconds": [round(c, 2) for c in (scene_cuts or [])],
        "style_recipe": json.loads(recipe.model_dump_json()) if recipe else None,
        "library_manifest": json.loads(manifest)}, ensure_ascii=False)
    if api_key:
        import os
        if os.getenv("CLAUDE_SPEND_APPROVED") != "1":
            raise RuntimeError("paid Claude planning is disabled: CLAUDE_SPEND_APPROVED=1 "
                               "required per explicit user spend approval (key presence is not approval)")
        r = httpx.post("https://api.anthropic.com/v1/messages",
                       headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                       json={"model": model, "max_tokens": CLAUDE_MAX_OUTPUT_TOKENS, "system": PLANNER_SYSTEM,
                             "messages": [{"role": "user", "content": user_msg}]}, timeout=120)
        r.raise_for_status()
        body = r.json()
        blocks = body.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = body.get("usage")  # real dollars come from this, even when the text is unusable
        if not text.strip():
            err = RuntimeError("claude returned no text block: types=%s stop_reason=%s usage=%s" % (
                [b.get("type") for b in blocks], body.get("stop_reason"), usage))
            err.usage = usage
            raise err  # {input_tokens, output_tokens} — real dollars come from this
    else:
        import os
        if os.getenv("GEMINI_VERIFIED_FREE") != "1" and os.getenv("GEMINI_PAID_APPROVED") != "1":
            raise RuntimeError("Gemini billing tier unverified; planner is fail-closed")
        r = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}",
            json={"system_instruction": {"parts": [{"text": PLANNER_SYSTEM}]},
                  "contents": [{"parts": [{"text": user_msg}]}],
                  "generationConfig": {"maxOutputTokens": GEMINI_MAX_OUTPUT_TOKENS}}, timeout=120)
        r.raise_for_status()
        body = r.json()
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        um = body.get("usageMetadata", {})
        usage = {"input_tokens": um.get("promptTokenCount", 0),
                 "output_tokens": um.get("candidatesTokenCount", 0)}
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise RuntimeError("planner returned no JSON")
    # our project_id wins even if the model echoes one back
    edl, dropped = _lenient_edl(project_id, json.loads(m.group(0)))
    _META.last = {"dropped": dropped, "raw": text}
    edl = enforce_intent(edl, instruction, recipe, source_duration)
    for o in edl.overlays:
        o.start = _snap_to_cuts(o.start, scene_cuts)
    return edl.remap_to_output(), usage


def _longest_word(text: str) -> str:
    words = [w.strip(".,!?:;…-\u200f") for w in text.split()]
    words = [w for w in words if len(w) >= 4]
    return max(words, key=len) if words else ""


def apply_motion(edl, instruction: str):
    """Opt-in motion, applied ONLY when this request explicitly asks for it
    (animated captions / zoom). Caption-only requests stay static. Operates on
    output-time EDL. Emphasis word choice is a simple heuristic (longest word),
    not semantic understanding."""
    ins = (instruction or "").lower()
    if any(w in ins for w in _ANIM_WORDS):
        for c in edl.captions:
            c.animate = "pop"
            if not c.emphasis:
                c.emphasis = _longest_word(c.text) or None
    if any(w in ins for w in _ZOOM_WORDS):
        from .edl import Zoom
        caps = sorted(edl.captions, key=lambda c: c.start)
        edl.zooms = [Zoom(start=c.start, duration=0.6, amount=0.08) for c in caps[::2]]
    return edl
