"""Free-form Hebrew chat answers via Gemini's free tier. Used only when a
message is not an editing instruction (no pending video, no last project), so
the bot can actually answer questions in Telegram, not just report status.
Falls back to the static HELP text when no key is configured or the call fails.
Spend: the free tier bills $0 within rate limits; usage is still recorded."""
import httpx
from .config import settings

GEMINI_FREE_MODEL = "gemini-3.8-flash"  # AI Studio free tier; $0 within rate limits

CHAT_SYSTEM = ("You are the owner's personal AI video editor chatting in Hebrew. "
               "Answer briefly in Hebrew (2-3 sentences max). You can explain what you do: "
               "edit videos by instruction, Hebrew captions, music, effects, revisions in the "
               "same chat. Never invent capabilities you do not have. No promises about timing. "
               "Never claim you are editing, trimming, rendering or working on a video; if the "
               "user asks you to edit but you have no video in this chat, tell them to send the video again.")

def answer(question: str) -> str:
    """Return a Hebrew answer, or '' when unavailable (caller sends HELP).
    Fail-closed while the key's billing tier is unverified: requires
    GEMINI_VERIFIED_FREE=1 in the env after the free tier is confirmed."""
    import os
    if os.getenv("GEMINI_VERIFIED_FREE") != "1":
        return ""
    if not settings.gemini_key:
        return ""
    try:
        r = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_FREE_MODEL}:generateContent?key={settings.gemini_key}",
            json={"system_instruction": {"parts": [{"text": CHAT_SYSTEM}]},
                  "contents": [{"parts": [{"text": question}]}],
                  "generationConfig": {"maxOutputTokens": 300}},
            timeout=30)
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return ""
