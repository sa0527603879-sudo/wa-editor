"""Learning loop v2: distil the owner's ratings and comments into short standing rules.

After each new comment the bot calls distill(); Claude reads every rated reel + comment and rewrites the rule list
(merging duplicates, dropping rules later feedback contradicts). Rules live in data/feedback/rules.json, are shown
to the owner (/feedback) who can delete any of them, and go into every Claude prompt via as_prompt().
Rules the owner deleted are remembered and never re-learned from the same evidence."""
import json, os, time
from typing import Literal
from pydantic import BaseModel, Field
from editor.feedback import store
from editor.llm import client

MODEL = os.environ.get("WA_RULES_MODEL", "claude-sonnet-5-5")
AREAS = Literal["moments", "hooks", "length", "captions", "style", "pacing", "audio", "framing", "other"]

class Rule(BaseModel):
    area: AREAS = Field(description="what part of the edit the rule is about")
    rule_he: str = Field(description="the rule in plain short Hebrew, as the owner would say it")
    rule_en: str = Field(description="the same rule in English, imperative, for an editing model")
    evidence: int = Field(description="how many rated reels/comments support it")

class Rules(BaseModel):
    rules: list[Rule]

SYSTEM = """You turn one video owner's feedback on reels into a short list of standing editing rules.
Input: every reel he rated (1-5), with its style, hook, length and his comments, plus rules he explicitly deleted.
Write at most 12 rules, most important first. Only rules the feedback actually supports; a single strong comment is
enough evidence. Merge duplicates. When later feedback contradicts an earlier rule, keep the later one.
Never re-create a deleted rule. Rules must be concrete and actionable (e.g. "captions larger", "do not cut the last
sentence", "avoid luxury-minimal for history podcasts"), not vague praise."""

def path():
    return store.DIR / "rules.json"

def load() -> dict:
    p = path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else dict(rules=[], deleted=[], updated=None)

def save(d: dict):
    store.DIR.mkdir(parents=True, exist_ok=True); path().write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")

def distill(cap_usd: float | None = None) -> dict:
    """Rebuild the rule list from all feedback. Returns the new state (unchanged if no key or no feedback)."""
    d = load(); evidence = store.as_prompt(max_items=60)
    if not evidence or not os.environ.get("ANTHROPIC_API_KEY"):
        return d
    cap = cap_usd if cap_usd is not None else float(os.environ.get("WA_LLM_CAP_USD", "100"))
    deleted = "\n".join(f"- {x}" for x in d.get("deleted", [])) or "(none)"
    parsed, meta = client.call("rules", MODEL, SYSTEM, f"{evidence}\n\nRULES THE OWNER DELETED:\n{deleted}", Rules, cap, max_tokens=3000, effort="low")
    d.update(rules=[r.model_dump() for r in parsed.rules][:12], updated=time.strftime("%Y-%m-%d %H:%M:%S"), last_cost_usd=meta.get("cost_usd"))
    save(d); return d

def delete(i: int) -> str | None:
    """Owner vetoes rule number i (1-based). Returns its Hebrew text, or None if out of range."""
    d = load()
    if not 1 <= i <= len(d["rules"]):
        return None
    r = d["rules"].pop(i - 1); d.setdefault("deleted", []).append(r["rule_en"]); save(d); return r["rule_he"]

def as_prompt() -> str:
    rs = load()["rules"]
    if not rs:
        return ""
    return ("OWNER'S STANDING RULES (learned from his feedback; follow them unless his request for this episode says otherwise):\n"
            + "\n".join(f"- [{r['area']}] {r['rule_en']}" for r in rs))

def summary_he() -> str:
    rs = load()["rules"]
    if not rs:
        return "עוד אין כללים. הם נוצרים מההערות שאתה כותב אחרי הדירוג."
    return "הכללים שלמדתי ממך:\n" + "\n".join(f"{i}. {r['rule_he']}" for i, r in enumerate(rs, 1))
