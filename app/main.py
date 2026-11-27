"""WhatsApp entrypoint. Receives GreenAPI webhooks, pairs a video with the
voice/text instruction, runs the edit pipeline in the background, delivers.
Live sends are gated on GREENAPI env being configured AND EDITOR_CHAT_ID set."""
import asyncio
from pathlib import Path
from fastapi import FastAPI, Request
from .config import settings
from .greenapi import GreenApiClient, parse_webhook
from .pipeline import run_edit

app = FastAPI()
client = GreenApiClient()
_pending_video: dict = {}  # chat_id -> last downloaded video path

@app.get("/health")
def health():
    return {"ok": True, "greenapi_configured": settings.greenapi_ready,
            "claude_configured": bool(settings.anthropic_key)}

@app.on_event("startup")
def startup():
    from .security import JobJournal
    from pathlib import Path as _P
    interrupted = JobJournal(_P(settings.data_dir)).interrupted()
    if interrupted:
        import logging
        logging.getLogger("wa-editor").warning("interrupted jobs marked: %s", [j["id"] for j in interrupted])

@app.post("/webhook")
async def webhook(req: Request, secret: str = ""):
    import os
    expected = os.getenv("GREENAPI_WEBHOOK_SECRET", "")
    if expected and secret != expected:
        return {"ignored": "bad secret"}
    payload = await req.json()
    ev = parse_webhook(payload)
    if not ev:
        return {"ignored": True}
    from .security import Idempotency
    from pathlib import Path as _P
    if ev.get("message_id") and not Idempotency(_P(settings.data_dir)).is_new(ev["message_id"]):
        return {"ignored": "duplicate"}
    chat_id = ev["chat_id"]
    if settings.editor_chat_id and chat_id != settings.editor_chat_id:
        return {"ignored": "not the editor chat"}
    if ev.get("media") == "video":
        dest = Path(settings.data_dir) / "inbox" / f"{ev['message_id']}.mp4"
        dest.parent.mkdir(parents=True, exist_ok=True)
        await client.download_file(chat_id, ev["download_id"], dest)
        _pending_video[chat_id] = dest
        if settings.greenapi_ready:
            await client.send_text(chat_id, "קיבלתי את הסרטון. שלח הקלטה או טקסט עם ההוראות.")
        return {"received": "video"}
    if ev.get("media") == "audio" or ev.get("text"):
        video = _pending_video.pop(chat_id, None)
        if not video:
            if settings.greenapi_ready:
                await client.send_text(chat_id, "קודם שלח סרטון, ואחריו את ההוראה.")
            return {"waiting_for": "video"}
        instruction = ev.get("text", "")
        job_id = ev.get("message_id", "job")
        asyncio.create_task(_process(chat_id, video, instruction, ev, job_id))
        return {"started": True}
    return {"ignored": True}

@app.post("/telegram-webhook")
async def telegram_webhook(req: Request):
    import os
    from .telegram import TelegramClient, parse_update
    # official verification: secret_token set at setWebhook arrives in this header
    expected = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
    if expected and req.headers.get("x-telegram-bot-api-secret-token", "") != expected:
        return {"ignored": "bad secret"}
    payload = await req.json()
    ev = parse_update(payload)
    if not ev:
        return {"ignored": True}
    from .security import Idempotency
    from pathlib import Path as _P
    if not Idempotency(_P(settings.data_dir)).is_new(f"tg-{ev['message_id']}"):
        return {"ignored": "duplicate"}
    chat_id = str(ev["chat_id"])
    if settings.telegram_editor_chat_id and chat_id != settings.telegram_editor_chat_id:
        return {"ignored": "not the editor chat"}
    tg = TelegramClient()
    if ev.get("media") == "video":
        dest = Path(settings.data_dir) / "inbox" / f"tg-{ev['message_id']}.mp4"
        dest.parent.mkdir(parents=True, exist_ok=True)
        await tg.download_file(ev["file_id"], dest)
        _pending_video[chat_id] = dest
        if settings.telegram_ready:
            await tg.send_text(chat_id, "קיבלתי את הסרטון. שלח הקלטה או טקסט עם ההוראות.")
        return {"received": "video"}
    if ev.get("media") == "audio" or ev.get("text"):
        video = _pending_video.pop(chat_id, None)
        if not video:
            if settings.telegram_ready:
                await tg.send_text(chat_id, "קודם שלח סרטון, ואחריו את ההוראה.")
            return {"waiting_for": "video"}
        asyncio.create_task(_process_tg(chat_id, video, ev))
        return {"started": True}
    return {"ignored": True}

async def _process_tg(chat_id: str, video: Path, ev: dict):
    from .security import JobJournal
    from .telegram import TelegramClient
    tg = TelegramClient()
    job_id = f"tg-{ev.get('message_id', 'job')}"
    journal = JobJournal(Path(settings.data_dir))
    journal.write(job_id, "running", {"chat": chat_id})
    try:
        instruction = ev.get("text", "")
        if ev.get("media") == "audio":
            voice = Path(settings.data_dir) / "inbox" / f"{job_id}.ogg"
            await tg.download_file(ev["file_id"], voice)
            from .transcribe import transcribe
            instruction = transcribe(voice, settings.whisper_model, settings.whisper_compute).text
        if settings.telegram_ready:
            await tg.send_text(chat_id, "עובד על זה.")
        result = await asyncio.to_thread(run_edit, video, instruction, Path(settings.data_dir))
        if settings.telegram_ready:
            if result["qc_passed"]:
                out = Path(result["output"])
                big = out.stat().st_size > 45 * 1024 * 1024  # cloud sendVideo caps at 50MB
                await tg.send_video(chat_id, out, caption="מוכן", as_document=big)
            else:
                await tg.send_text(chat_id, "הבדיקה האוטומטית מצאה בעיה: " + "; ".join(result["failures"][:3]))
        journal.write(job_id, "done" if result["qc_passed"] else "qc_failed")
    except Exception as e:
        journal.write(job_id, "failed", {"error": str(e)[:300]})
        if settings.telegram_ready:
            await tg.send_text(chat_id, "משהו נכשל בעיבוד. השגיאה נשמרה לבדיקה.")

async def _process(chat_id: str, video: Path, instruction: str, ev: dict, job_id: str = "job"):
    from .security import JobJournal
    journal = JobJournal(Path(settings.data_dir))
    journal.write(job_id, "running", {"chat": chat_id})
    try:
        # voice instruction transcription happens inside run_edit via transcript flow;
        # for voice instructions we transcribe the voice note first
        if ev.get("media") == "audio":
            voice = Path(settings.data_dir) / "inbox" / f"{ev['message_id']}.ogg"
            await client.download_file(chat_id, ev["download_id"], voice)
            from .transcribe import transcribe
            instruction = transcribe(voice, settings.whisper_model, settings.whisper_compute).text
        if settings.greenapi_ready:
            await client.send_text(chat_id, "עובד על זה.")
        result = await asyncio.to_thread(run_edit, video, instruction, Path(settings.data_dir))
        if settings.greenapi_ready:
            if result["qc_passed"]:
                await client.send_file(chat_id, Path(result["output"]), caption="מוכן")
            else:
                await client.send_text(chat_id, "הבדיקה האוטומטית מצאה בעיה: " + "; ".join(result["failures"][:3]))
        journal.write(job_id, "done" if result["qc_passed"] else "qc_failed")
    except Exception as e:
        journal.write(job_id, "failed", {"error": str(e)[:300]})
        if settings.greenapi_ready:
            await client.send_text(chat_id, "משהו נכשל בעיבוד. השגיאה נשמרה לבדיקה.")
        raise
