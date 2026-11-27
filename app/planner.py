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
Rules: Hebrew captions are phrase-level (a full stable sentence or phrase per caption, never single jumping words). Overlays are short labels. Pick music_id/sfx_id only from the provided library manifest ids. When scene_cuts_seconds are provided, place overlay start times exactly on the nearest cut so graphics enter on scene changes. Never invent text the user did not say. Cut timestamps must stay inside the source duration you are given."""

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

def _instruction_supported(instruction: str) -> bool:
    t = (instruction or "").strip()
    if not t:
        return True  # no instruction: default captioned pass-through
    if any(w in t for w in _CAPTION_WORDS + _MUSIC_WORDS + _NO_MUSIC_WORDS):
        return True
    if any(w in t for w in _TRIM_WORDS) and _parse_trim_seconds(t, 10**9):
        return True
    return False

def _offline_plan(project_id: str, source_duration: float, transcript: Transcript, instruction: str,
                  library: Library, recipe=None) -> EditDecisionList:
    dur = max(source_duration, 1.0)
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
    shorten_requested = bool(trim_to) or any(w in (instruction or "") for w in _TRIM_WORDS + ("שקטים", "דד-אייר", "dead air"))
    style_autocut = bool(getattr(recipe, "auto_cut_silence", False))
    if shorten_requested or style_autocut:
        segments = [Segment(source_start=st, source_end=en) for st, en in _speech_segments(transcript, dur)]
        if not segments:
            segments = [Segment(source_start=0.0, source_end=dur)]
    else:
        # preserve the full source: an isolated captions/music request must not
        # silently shorten the video (same intent-preservation rule as music)
        segments = [Segment(source_start=0.0, source_end=dur)]
    wants_music = any(w in (instruction or "") for w in _MUSIC_WORDS) and not any(w in (instruction or "") for w in _NO_MUSIC_WORDS)
    mood = list(getattr(recipe, "music_mood_tags", None) or [])
    music = None
    if wants_music or mood:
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

def plan(project_id: str, source_duration: float, transcript: Transcript, instruction: str,
         library: Library, api_key: str = "", model: str = "claude-sonnet-5-5",
         scene_cuts=None, recipe=None) -> EditDecisionList:
    if not api_key:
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
    r = httpx.post("https://api.anthropic.com/v1/messages",
                   headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                   json={"model": model, "max_tokens": 4096, "system": PLANNER_SYSTEM,
                         "messages": [{"role": "user", "content": user_msg}]}, timeout=120)
    r.raise_for_status()
    body = r.json()
    text = body["content"][0]["text"]
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise RuntimeError("planner returned no JSON")
    usage = body.get("usage")  # {input_tokens, output_tokens} — real dollars come from this
    edl = EditDecisionList(project_id=project_id, **json.loads(m.group(0)))
    for o in edl.overlays:
        o.start = _snap_to_cuts(o.start, scene_cuts)
    return edl.remap_to_output(), usage
