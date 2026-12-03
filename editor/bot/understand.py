"""Understands the owner's free-form Telegram messages with Claude (instead of keyword regex).

  understand(text) -> dict(intent, n, style, min_s, max_s, focus, avoid, reply_he, ...)

intent "instruction": a request for the next job (n reels, style, length, what to look for, what to avoid);
intent "question": anything else (a question about the bot, chit-chat) -> reply_he is the answer.
Uses the cheapest model (Haiku 5.5, a fraction of a cent per message). Without ANTHROPIC_API_KEY, or on any error,
it falls back to the regex parser (test_bot.parse_request) so the bot never stops working."""
import os
from typing import Literal, Optional
from pydantic import BaseModel, Field
from editor.llm import client

MODEL = os.environ.get("WA_UNDERSTAND_MODEL", "claude-haiku-5-5")
STYLES = ["editorial-clean", "bold-social", "documentary-serif", "tech-precise", "luxury-minimal", "cinematic", "viral-bold"]

class Understood(BaseModel):
    intent: Literal["instruction", "question"] = Field(description="instruction = what to do with a podcast/video; question = anything else")
    n: int = Field(description="number of reels requested, 1-6; 3 if not said")
    style: Optional[Literal["editorial-clean", "bold-social", "documentary-serif", "tech-precise", "luxury-minimal", "cinematic", "viral-bold"]] = Field(
        description="design language if the owner asked for a look, else null")
    min_s: int = Field(description="minimum reel length in seconds; 25 if not said")
    max_s: int = Field(description="maximum reel length in seconds; 55 if not said")
    focus: str = Field(description="in Hebrew: what kind of moments the owner wants (topic, tone, e.g. funny, emotional, a specific subject); empty if none")
    avoid: str = Field(description="in Hebrew: what the owner does not want (e.g. the intro, ads, a topic); empty if none")
    reply_he: str = Field(description="short plain Hebrew reply to the owner. instruction: one sentence confirming what you understood. "
                                      "question: the answer, max 4 sentences")

SYSTEM = """You are the front desk of a Telegram video-editing bot. Its only user is the owner, who writes in Hebrew,
casually, sometimes with typos or voice-to-text mistakes. Decide whether the message is an instruction for editing a
podcast/video into short vertical reels, or a question/other. Extract the instruction faithfully; never invent wishes.
Style names map from Hebrew: יוקרתי/מינימלי/אלגנטי -> luxury-minimal; ויראלי/אנרגטי/קצבי/טיקטוק -> viral-bold;
קולנועי/דרמטי -> cinematic; נקי/עיתונאי -> editorial-clean; דוקומנטרי -> documentary-serif; טכנולוגי -> tech-precise;
נועז/רשתות -> bold-social.
What the bot can do today: take one audio or video file (up to 20MB, or a Google Drive link), transcribe Hebrew,
choose the best moments with Claude, write a hook title, render vertical 9:16 reels with Hebrew captions in one of 7
design styles, and learn from 1-5 ratings and comments. Not yet: multi-camera editing, a full long edit, music,
sound effects, B-roll (they are being built). Answer questions honestly about this. Always reply in plain, short Hebrew."""

def understand(text: str, cap_usd: float | None = None) -> dict:
    from editor.bot.test_bot import parse_request  # regex fallback lives with the bot
    base = parse_request(text)
    if not text.strip() or not os.environ.get("ANTHROPIC_API_KEY"):
        return dict(base, intent="instruction", focus="", avoid="", reply_he="", brain="rules")
    cap = cap_usd if cap_usd is not None else float(os.environ.get("WA_LLM_CAP_USD", "100"))
    try:
        u, meta = client.call("understand", MODEL, SYSTEM, text[:2000], Understood, cap, max_tokens=1500, effort="low")
    except Exception as e:
        return dict(base, intent="instruction", focus="", avoid="", reply_he="", brain="rules", error=f"{type(e).__name__}: {e}"[:300])
    n = max(1, min(6, u.n)); lo = max(12, min(90, u.min_s)); hi = max(lo + 8, min(90, u.max_s))
    notes = list(base["notes"]) + ([f"ביקשת {u.n}; התקרה בבדיקה היא 6"] if u.n > 6 else [])
    return dict(n=n, style=u.style, min_s=lo, max_s=hi, notes=notes, raw=text, intent=u.intent, focus=u.focus.strip(),
                avoid=u.avoid.strip(), reply_he=u.reply_he.strip(), brain="claude", cost_usd=meta.get("cost_usd", 0.0))

def request_for_prompt(req: dict) -> str:
    """The owner's wishes as one line for the moments prompt (his own words + what Claude extracted)."""
    parts = [req.get("raw", "").strip()]
    if req.get("focus"): parts.append(f"Wanted: {req['focus']}")
    if req.get("avoid"): parts.append(f"Avoid: {req['avoid']}")
    if req.get("change"): parts.append(f"The owner rejected the previous plan and asked: {req['change']}")
    return " | ".join(p for p in parts if p)
