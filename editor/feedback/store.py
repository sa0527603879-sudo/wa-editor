"""Owner feedback on delivered reels: the learning loop.

Every reel the bot sends is registered (data/feedback/sent.jsonl: what was made and how). The owner rates it 1-5 and
may add a free comment (data/feedback/feedback.jsonl: one event per rating or comment). Past feedback flows back into
the system three ways:
  - as_prompt(): a compact block of rated past reels + comments, appended to the Claude prompts (moments + hooks);
  - best_style(): the default design language when the request names none (highest mean rating, enough votes);
  - summary(): plain Hebrew stats for the /feedback command.
Plain JSONL, append-only, so nothing is ever lost and the files can be read by hand."""
import json, os, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIR = Path(os.environ.get("WA_FEEDBACK_DIR") or ROOT / "data" / "feedback")   # mock runs use their own dir
SENT = DIR / "sent.jsonl"
EVENTS = DIR / "feedback.jsonl"

def _append(path: Path, obj: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")

def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass  # a half-written line from a crash must not break the bot
    return out

def register_sent(key: str, message_id: int | None, **info):
    """Remember a delivered reel. key = '<job>/<reelN>'; info: style, hook, first, s, e, lang, brain, src, why."""
    _append(SENT, dict(key=key, message_id=message_id, ts=time.strftime("%Y-%m-%d %H:%M:%S"), **info))

def key_for_message(message_id: int) -> str | None:
    for r in reversed(_read(SENT)):
        if r.get("message_id") == message_id:
            return r["key"]
    return None

def add_rating(key: str, rating: int):
    if not 1 <= int(rating) <= 5:
        raise ValueError("rating must be 1-5")
    _append(EVENTS, dict(key=key, rating=int(rating), ts=time.strftime("%Y-%m-%d %H:%M:%S")))

def add_comment(key: str, comment: str):
    comment = (comment or "").strip()
    if comment:
        _append(EVENTS, dict(key=key, comment=comment[:1000], ts=time.strftime("%Y-%m-%d %H:%M:%S")))

def reels() -> list[dict]:
    """One record per reel that has any feedback: sent info + latest rating + all comments, oldest first."""
    sent = {r["key"]: r for r in _read(SENT)}
    by_key: dict[str, dict] = {}
    for ev in _read(EVENTS):
        r = by_key.setdefault(ev["key"], dict(sent.get(ev["key"], {"key": ev["key"]}), comments=[], rating=None, last_ts=ev["ts"]))
        if "rating" in ev:
            r["rating"] = ev["rating"]
        if ev.get("comment"):
            r["comments"].append(ev["comment"])
        r["last_ts"] = ev["ts"]
    return sorted(by_key.values(), key=lambda r: r["last_ts"])

def as_prompt(max_items: int = 20) -> str:
    """Owner taste for the LLM prompts. Empty string when there is no feedback yet (prompts stay unchanged)."""
    rs = [r for r in reels() if r.get("rating") or r["comments"]][-max_items:]
    if not rs:
        return ""
    lines = []
    for r in rs:
        parts = [f"rating {r['rating']}/5" if r.get("rating") else "not rated"]
        if r.get("style"): parts.append(f"style {r['style']}")
        if r.get("hook"): parts.append(f"hook \"{r['hook'][:80]}\"")
        if r.get("first"): parts.append(f"opened on \"{r['first'][:80]}\"")
        if r.get("s") is not None and r.get("e") is not None: parts.append(f"{r['e'] - r['s']:.0f}s long")
        if r["comments"]: parts.append("owner said: " + " | ".join(c[:300] for c in r["comments"]))
        lines.append("- " + "; ".join(parts))
    return ("OWNER FEEDBACK ON PAST REELS (the owner is the only viewer that matters; learn his taste: repeat what he "
            "rated 4-5, avoid what he rated 1-2 and anything his comments complain about):\n" + "\n".join(lines))

def style_stats() -> dict[str, dict]:
    st: dict[str, list[int]] = {}
    for r in reels():
        if r.get("rating") and r.get("style"):
            st.setdefault(r["style"], []).append(r["rating"])
    return {k: dict(n=len(v), mean=round(sum(v) / len(v), 2)) for k, v in st.items()}

def best_style(candidates: list[str] | None = None, min_votes: int = 2) -> str | None:
    """Highest-rated style with at least min_votes ratings and mean >= 3, else None (caller keeps its default)."""
    st = {k: v for k, v in style_stats().items() if v["n"] >= min_votes and v["mean"] >= 3 and (not candidates or k in candidates)}
    return max(st, key=lambda k: (st[k]["mean"], st[k]["n"])) if st else None

def summary() -> str:
    rs = reels(); rated = [r for r in rs if r.get("rating")]
    if not rs:
        return "עוד אין משוב. אחרי כל ריל אפשר ללחוץ על ציון 1-5 ולכתוב הערה."
    mean = sum(r["rating"] for r in rated) / len(rated) if rated else 0
    lines = [f"משוב שנאסף: {len(rated)} ציונים, {sum(len(r['comments']) for r in rs)} הערות. ממוצע: {mean:.1f}/5."]
    for style, v in sorted(style_stats().items(), key=lambda kv: -kv[1]["mean"]):
        lines.append(f"• {style}: {v['mean']}/5 ({v['n']} ציונים)")
    last = [c for r in rs for c in r["comments"]][-3:]
    if last:
        lines.append("הערות אחרונות:\n" + "\n".join(f"– {c[:150]}" for c in last))
    return "\n".join(lines)
