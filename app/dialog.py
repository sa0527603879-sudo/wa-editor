"""Natural Hebrew conversation layer for the Telegram editor. Deterministic and
offline: it works with no model key and never claims a capability it lacks.

- classify(): what the owner's message is (status, capabilities, plan preview,
  approval, decline, standing-style command, edit, chat).
- Provider state is read from the real env gates and described truthfully.
- Provider dispatch: an instruction the offline engine can do runs offline.
  One it cannot do needs an ACTIVATED paid provider AND a one-shot approval
  (bound to this exact instruction, expires, consumed on use). No activated
  provider -> the bot says so and offers what it can do instead.
- Standing styles: persistent defaults (kinetic captions, zoom, no music...)
  stored in the git-versioned prefs dir and applied to every later edit unless
  the request contradicts them."""
import hashlib, json, os, re, time
from pathlib import Path

YES = ("כן", "אשר", "מאשר", "אישור", "סבבה", "בסדר", "yes", "ok", "אוקיי", "קדימה")
NO = ("לא", "בטל", "עזוב", "ביטול", "no", "cancel")
APPROVAL_TTL_S = 600

# ---------- provider state ----------

def provider_state(env=None, data_dir=None) -> dict:
    """Claude counts as active only with the key, the approval flag AND a valid
    per-run claim. Without a claim it is off, whatever else is configured."""
    e = os.environ if env is None else env
    claude = bool(e.get("ANTHROPIC_API_KEY")) and e.get("CLAUDE_SPEND_APPROVED") == "1"
    if claude:
        from . import claim
        claude = claim.peek(data_dir or e.get("DATA_DIR", "./data")) is not None
    gem = bool(e.get("GEMINI_API_KEY")) and e.get("GEMINI_PAID_APPROVED") == "1" \
        and float(e.get("GEMINI_PAID_TOTAL_CAP_USD", "0") or 0) > 0
    return {"claude": claude, "gemini_paid": gem, "offline": True,
            "claude_queueable": (not claude) and e.get("CLAUDE_QUEUE_ENABLED") == "1"}

def describe_state(state: dict) -> str:
    if not state["claude"] and not state["gemini_paid"]:
        return ("מצב נוכחי: offline מלא. אני מבין הוראות לפי כללים קבועים בלבד "
                "(חיתוך, טווחים, כתוביות, מוזיקה, כתוביות מונפשות, זום מרכזי, סגנון שלמדתי), "
                "בלי מודל בענן. הוראות חופשיות ומורכבות יותר דורשות הפעלת ספק בתשלום באישור נפרד שלך.")
    on = [n for n, k in (("Claude", "claude"), ("Gemini בתשלום", "gemini_paid")) if state[k]]
    return ("ספקים פעילים: " + ", " .join(on) + ". כל שימוש בהם בא עם הצעת עלות ושאלה, "
            "ורק ״כן״ שלך על ההצעה הספציפית מפעיל אותם, פעם אחת.")

CAPABILITIES = ("מה אני יודע לעשות: לחתוך לאורך או לטווחים, להסיר רגעי שקט, כתוביות בעברית, "
                "כתוביות מונפשות (קינטיות), זום מרכזי, מוזיקה או בלעדיה, לשנות מהירות, ללמוד סגנון מסרטון, "
                "ולתקן את אותו סרטון בשיחה. מה אני לא יודע: זום על פנים, מעקב אחרי אדם, אפקטי קול תואמים אוטומטית.")

# ---------- classification ----------

def _norm(t: str) -> str:
    return re.sub(r"[\s.!?,]+$", "", (t or "").strip().lower())

def is_yes(t: str) -> bool:
    return _norm(t) in YES

def is_no(t: str) -> bool:
    return _norm(t) in NO

_STANDING_MARK = ("מעכשיו", "תמיד", "כברירת מחדל", "כברירת-מחדל", "בכל עריכה", "ברירת מחדל")
_STOP_MARK = ("תפסיק", "בלי יותר", "אל תוסיף יותר", "תוריד את ברירת", "כבה")

def classify(text: str, has_video: bool, has_project: bool) -> str:
    t = (text or "").strip()
    n = _norm(t)
    if not t:
        return "empty"
    if is_yes(t):
        return "yes"
    if is_no(t):
        return "no"
    if parse_standing(t):
        return "standing"
    if "סגנונות" in t and any(w in t for w in ("אילו", "מה", "הצג", "רשימה")) or "ברירות המחדל" in t or "מה שמרת" in t:
        return "show_standing"
    if any(w in t for w in ("מצב", "סטטוס", "מה קורה", "איזה ספק", "offline", "אופליין")) and not has_video:
        return "status"
    if any(w in t for w in ("מה אתה יודע", "מה אתה יכול", "מה אפשר", "יכולות", "עזרה")):
        return "capabilities"
    if any(w in t for w in ("מה תעשה", "מה אתה מתכנן", "תכנן", "תכנית", "תוכנית", "תציע")):
        return "plan" if (has_video or has_project) else "chat"
    if n in ("היי", "שלום", "הי", "בוקר טוב", "ערב טוב", "מה נשמע", "מה קורה"):
        return "greeting"
    return "edit" if (has_video or has_project) else "chat"

FREEFORM_MARKERS = ("משהו", "קצבי", "מקצועי", "מרגש", "דרמטי", "קולנועי", "יפה", "מגניב", "ויראלי",
                    "תדגיש", "הדגש", "חשובות", "חשוב", "אווירה", "רילס", "טיקטוק", "תשפר", "שפר", "תשדרג",
                    "אנרגטי", "נקי", "סטייל", "בטוב טעם", "תחליט", "תבחר", "לפי מה שנראה")

# ---------- plan preview ----------

def describe_plan(instruction: str) -> dict:
    """Which clauses the offline engine can honor and which it cannot."""
    from .planner import _CLAUSE_SPLIT, _clause_known
    clauses = [c.strip() for c in _CLAUSE_SPLIT.split(instruction or "") if c.strip()]
    # the offline engine matches keywords; a clause with open-ended taste words
    # ("something rhythmic and professional", "emphasize what matters") is
    # free-form: keyword matching must not pretend to have understood it
    known = lambda c: _clause_known(c) and not any(w in c for w in FREEFORM_MARKERS)
    ok = [c for c in clauses if known(c)]
    bad = [c for c in clauses if not known(c)]
    return {"supported": ok, "unsupported": bad, "offline_ok": bool(clauses) and not bad}

def plan_text(instruction: str, state: dict) -> str:
    p = describe_plan(instruction)
    if not instruction.strip():
        return "אין הוראה מפורשת: אעשה מעבר בסיסי עם כתוביות. כתוב מה תרצה."
    out = []
    if p["supported"]:
        out.append("אעשה offline: " + "; ".join(p["supported"]))
    if p["unsupported"]:
        out.append("לא אצליח offline: " + "; ".join(p["unsupported"]))
        if not (state["claude"] or state["gemini_paid"]):
            out.append("אין כרגע ספק מופעל, אז את החלק הזה לא אבצע ולא אמציא. אפשר לבקש ממני לבצע רק את החלק שאני מכיר.")
    return "\n".join(out)

def explain_unsupported(instruction: str) -> str:
    p = describe_plan(instruction)
    head = "לא ביצעתי שום עריכה."
    if p["unsupported"]:
        head += " לא הבנתי או לא יודע לעשות: " + "; ".join(p["unsupported"]) + "."
    if p["supported"]:
        head += " את זה אני כן יודע: " + "; ".join(p["supported"]) + ". רוצה שאעשה רק את זה? כתוב שוב בלי החלק הלא מוכר."
    return head

# ---------- one-shot approvals ----------

def _apath(data_dir, chat_id) -> Path:
    return Path(data_dir) / f"approval-{chat_id}.json"

def _ih(instruction: str) -> str:
    return hashlib.sha256((instruction or "").strip().encode()).hexdigest()[:16]

def propose(data_dir, chat_id, provider: str, instruction: str, est_usd: float, now=None, queued: bool = False) -> str:
    """Store ONE pending proposal (replaces any older one) and return the Hebrew
    question. Nothing runs until consume() sees an explicit yes."""
    now = time.time() if now is None else now
    _apath(data_dir, chat_id).write_text(json.dumps(
        {"provider": provider, "ih": _ih(instruction), "instruction": instruction,
         "est_usd": est_usd, "queued": queued, "expires": now + APPROVAL_TTL_S}))
    name = {"claude": "Claude", "gemini_paid": "Gemini בתשלום"}.get(provider, provider)
    if queued:
        return (f"כדי לבצע את זה אצטרך {name}. התקרה המשוערת היא ${est_usd:.2f} (תקרה לפי טוקנים, לא הבטחה ולא חיוב סופי), "
                "והיא נלקחת מקרדיט פרומו קיים: בלי חיוב מזומן ובלי שתוסיף כסף חדש. "
                "לענות ״כן״ בתוך 10 דקות מאשר ריצה אחת בלבד על ההוראה הזו, כל דבר אחר מבטל. "
                "אחרי ה״כן״ הבקשה נשמרת בתור ומתחילה אחרי אימות מפוקח, בדרך כלל בתוך כמה דקות ולא מובטח תוך 5. "
                "אם היא נשארת בתור זמן רב (למשל עד אחרי שבת) אבקש ממך אישור מחדש לפני שאריץ.")
    return (f"כדי לבצע את זה אצטרך {name}. עלות משוערת עד ${est_usd:.2f} (הערכה לפי טוקנים, לא חיוב סופי). "
            "לענות ״כן״ מאשר ריצה אחת בלבד על ההוראה הזו. כל דבר אחר מבטל.")

def consume(data_dir, chat_id, text: str, now=None):
    """Return the pending proposal dict iff text is an explicit yes and it is
    unexpired; the proposal is deleted either way (strictly one-shot)."""
    p = _apath(data_dir, chat_id)
    if not p.exists():
        return None
    now = time.time() if now is None else now
    try:
        d = json.loads(p.read_text())
    except Exception:
        d = None
    p.unlink(missing_ok=True)
    if d and is_yes(text) and now <= d.get("expires", 0):
        return d
    return None

def has_pending(data_dir, chat_id) -> bool:
    return _apath(data_dir, chat_id).exists()

def dispatch(instruction: str, state: dict) -> dict:
    """Decide the provider. Offline whenever the offline engine can do it."""
    p = describe_plan(instruction)
    if p["offline_ok"] or not instruction.strip():
        return {"provider": "offline", "needs_approval": False}
    for prov, est in (("claude", 0.30), ("gemini_paid", 0.05)):
        if state.get(prov):
            return {"provider": prov, "needs_approval": True, "est_usd": est}
    if state.get("claude_queueable"):
        return {"provider": "claude", "needs_approval": True, "est_usd": 0.30, "queued": True}
    return {"provider": None, "needs_approval": False, "reason": "no provider activated"}

# ---------- standing styles ----------

_FEATURES = {
    "kinetic": (("קינטי", "מונפש", "אנימציית כתוביות", "אנימציה לכתוביות"), "כתוביות קינטיות"),
    "zoom": (("זום", "פאנץ"), "זום"),
    "no_music": (("בלי מוזיקה", "בלי מוסיקה", "ללא מוזיקה"), "בלי מוזיקה"),
    "captions": (("כתוביות", "כתובית"), "כתוביות"),
}

def parse_standing(text: str) -> dict:
    """'מעכשיו תמיד כתוביות קינטיות' -> {kinetic: True}; 'תפסיק עם הזום' -> {zoom: False}."""
    t = text or ""
    on = any(m in t for m in _STANDING_MARK)
    off = any(m in t for m in _STOP_MARK)
    if not (on or off):
        return {}
    out = {}
    for key, (words, _) in _FEATURES.items():
        if key == "captions" and "kinetic" in out:
            continue
        if any(w in t for w in words):
            out[key] = not off
    if "kinetic" in out and "captions" in out:
        out.pop("captions")
    return out

def _spath(prefs_dir) -> Path:
    return Path(prefs_dir) / "standing-styles.json"

def load_standing(prefs_dir) -> dict:
    p = _spath(prefs_dir)
    try:
        return json.loads(p.read_text()) if p.exists() else {}
    except Exception:
        return {}

def save_standing(prefs_dir, updates: dict, store=None) -> dict:
    cur = load_standing(prefs_dir)
    cur.update(updates)
    Path(prefs_dir).mkdir(parents=True, exist_ok=True)
    _spath(prefs_dir).write_text(json.dumps(cur, ensure_ascii=False, indent=2))
    if store is not None:
        store.commit_prefs("standing styles: " + ",".join(f"{k}={v}" for k, v in updates.items()))
    return cur

def describe_standing(cur: dict) -> str:
    on = [_FEATURES[k][1] for k, v in cur.items() if v and k in _FEATURES]
    return ("ברירות מחדל קבועות: " + ", ".join(on)) if on else "אין לי ברירות מחדל קבועות כרגע."

def apply_standing(instruction: str, cur: dict) -> str:
    """Append the standing defaults the request does not already contain or
    contradict. Only affects real edit instructions, never chat."""
    ins = instruction or ""
    # an explicit "only/just ..." or "no effects" request wins over every default
    if any(w in ins for w in ("רק כתוביות", "כתוביות בלבד", "בלבד", "בלי אפקטים", "בלי שום", "ללא אפקטים")):
        return ins
    add = []
    for key, v in cur.items():
        if not v or key not in _FEATURES:
            continue
        words, canon = _FEATURES[key]
        if any(w in ins for w in words):
            continue
        if key == "kinetic" and any(w in ins for w in ("כתוביות סטטיות", "בלי אנימציה")):
            continue
        if key == "zoom" and any(w in ins for w in ("בלי זום", "ללא זום")):
            continue
        if key == "no_music" and any(w in ins for w in ("מוזיקה", "מוסיקה", "שיר")):
            continue
        if key == "captions" and any(w in ins for w in ("בלי כתוביות", "ללא כתוביות")):
            continue
        add.append(canon)
    return (ins + (", " if ins.strip() and add else "") + ", ".join(add)).strip(", ") if add else ins

def ack_standing(updates: dict, cur: dict) -> str:
    names = [_FEATURES[k][1] for k in updates]
    verb = "שמרתי" if all(updates.values()) else "הסרתי"
    return f"{verb} כברירת מחדל קבועה: {', '.join(names)}. {describe_standing(cur)} אפשר לעקוף בכל הוראה."

# ---------- conversational replies without a model ----------

def small_talk(kind: str, state: dict, standing: dict) -> str:
    if kind == "status":
        return describe_state(state) + " " + describe_standing(standing)
    if kind == "capabilities":
        return CAPABILITIES
    if kind == "greeting":
        return "היי, אני כאן. שלח סרטון והוראה (או הקלטה), או שאל מה אני יודע לעשות."
    if kind == "show_standing":
        return describe_standing(standing)
    return ""


# ---------- cumulative instructions and declared fulfillment ----------

def _category(clause: str) -> str:
    from .planner import (_CAPTION_WORDS, _MUSIC_WORDS, _NO_MUSIC_WORDS, _ANIM_WORDS, _ZOOM_WORDS,
                          _EMPHASIS_WORDS, _cut_requested, _OVERLAY_WORDS)
    c = clause.lower()
    if any(w in c for w in _ANIM_WORDS + _EMPHASIS_WORDS):
        return "emphasis" if any(w in c for w in _EMPHASIS_WORDS) else "anim"
    if any(w in c for w in _ZOOM_WORDS):
        return "zoom"
    if _cut_requested(clause):
        return "cut"
    if any(w in c for w in _MUSIC_WORDS + _NO_MUSIC_WORDS):
        return "music"
    if any(w in c for w in _OVERLAY_WORDS):
        return "overlay"
    if any(w in c for w in _CAPTION_WORDS):
        return "captions"
    return "other:" + clause

def _clauses(text: str):
    from .planner import _CLAUSE_SPLIT
    return [c.strip() for c in _CLAUSE_SPLIT.split(text or "") if c.strip()]

def merge_instructions(prev: list, new: str) -> str:
    """Cumulative intent for a revision: earlier clauses stay unless the new
    request addresses the same kind of thing (a new cut replaces the old cut)."""
    new_cl = _clauses(new)
    new_cats = {_category(c) for c in new_cl}
    kept, seen = [], set()
    for ins in prev:
        for c in _clauses(ins):
            cat = _category(c)
            if cat in new_cats or c in seen:
                continue
            seen.add(c); kept.append(c)
    return ", ".join(kept + new_cl)

def is_motion_only(text: str) -> bool:
    cl = _clauses(text)
    return bool(cl) and all(_category(c) in ("anim", "zoom", "emphasis") for c in cl)

def fulfillment(instruction: str, edl, source_duration: float, dropped=None) -> dict:
    """Check what the final EDL actually contains against what was asked, and
    say so in Hebrew. Unfulfilled load-bearing requests make the edit partial."""
    from .planner import (_ZOOM_WORDS, _ANIM_WORDS, _EMPHASIS_WORDS, _MUSIC_WORDS, _NO_MUSIC_WORDS,
                          _CAPTION_WORDS, _cut_requested)
    ins = (instruction or "").lower()
    done, missing = [], []
    def chk(asked, ok, label):
        if asked:
            (done if ok else missing).append(label)
    chk(any(w in ins for w in _CAPTION_WORDS), bool(edl.captions), "כתוביות")
    chk(any(w in ins for w in _EMPHASIS_WORDS), any(c.emphasis for c in edl.captions), "הדגשת מילים")
    chk(any(w in ins for w in _ANIM_WORDS), any(c.animate for c in edl.captions), "כתוביות מונפשות")
    chk(any(w in ins for w in _ZOOM_WORDS), bool(edl.zooms), "זום")
    chk(any(w in ins for w in _MUSIC_WORDS) and not any(w in ins for w in _NO_MUSIC_WORDS),
        bool(edl.audio.music_id), "מוזיקה")
    if _cut_requested(instruction or "") and source_duration:
        chk(True, edl.expected_duration < source_duration - 0.2, "קיצור/חיתוך")
    for d in dropped or []:
        missing.append(f"פריט שנפסל בבדיקה ({d})")
    return {"done": done, "missing": missing, "partial": bool(missing)}

def fulfillment_text(f: dict) -> str:
    if not f["done"] and not f["missing"]:
        return ""
    t = ""
    if f["done"]:
        t += "בוצע: " + ", ".join(f["done"]) + ". "
    if f["missing"]:
        t += "לא בוצע: " + ", ".join(f["missing"]) + ". זו עריכה חלקית. "
    return t.strip()
