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

_last_project: dict = {}  # chat_id -> last completed project path (for revisions)

def _chat_state_path(chat_id: str) -> Path:
    return Path(settings.data_dir) / f"chat-state-{chat_id}.json"

def _save_chat_state(chat_id: str, pending: str | None = None, last_project: str | None = None):
    import json as _j
    p = _chat_state_path(chat_id)
    st = _j.loads(p.read_text()) if p.exists() else {}
    if pending is not None:
        st["pending_video"] = pending
    if last_project is not None:
        st["last_project"] = last_project
    p.write_text(_j.dumps(st))

def _load_chat_state(chat_id: str) -> dict:
    import json as _j
    p = _chat_state_path(chat_id)
    return _j.loads(p.read_text()) if p.exists() else {}

async def handle_telegram_event(ev: dict) -> dict:
    """Shared Telegram logic for webhook and polling modes. Pairing: video then
    instruction; a later instruction revises the last project in the same chat."""
    import asyncio as _aio
    from . import conversation as convo
    from .telegram import TelegramClient
    tg = TelegramClient()
    chat_id = str(ev["chat_id"])
    if settings.telegram_editor_chat_id and chat_id != settings.telegram_editor_chat_id:
        return {"ignored": "not the editor chat"}
    if ev.get("media") == "video":
        dest = Path(settings.data_dir) / "inbox" / f"tg-{ev['message_id']}.mp4"
        dest.parent.mkdir(parents=True, exist_ok=True)
        await tg.download_file(ev["file_id"], dest)
        _pending_video[chat_id] = dest
        _save_chat_state(chat_id, pending=str(dest))
        if settings.telegram_ready:
            await tg.send_text(chat_id, convo.ASK_INSTRUCTION)
        return {"received": "video"}
    if ev.get("text", "").strip() in ("/start", "/help"):
        if settings.telegram_ready:
            await tg.send_text(chat_id, convo.HELP)
        return {"sent": "help"}
    if ev.get("media") == "audio" or ev.get("text"):
        video = _pending_video.pop(chat_id, None)
        if not video:
            saved = _load_chat_state(chat_id).get("pending_video")
            if saved and Path(saved).exists():
                video = Path(saved)
        if video:
            instr_probe = ev.get("text", "")
            if not instr_probe and ev.get("media") != "audio":
                instr_probe = ""
            if instr_probe:
                from .reference import is_style_learn
                if is_style_learn(instr_probe):
                    _save_chat_state(chat_id, pending="")
                    _aio.create_task(_process_tg_learn_style(chat_id, Path(video), ev))
                    return {"started": "style-learn"}
            _save_chat_state(chat_id, pending="")
            _aio.create_task(_process_tg(chat_id, Path(video), ev))
            return {"started": True}
        last = _last_project.get(chat_id)
        if not last:
            saved = _load_chat_state(chat_id).get("last_project")
            if saved and Path(saved).exists():
                last = saved
        if last:
            _aio.create_task(_process_tg_revision(chat_id, Path(last), ev))
            return {"started": "revision"}
        # free-form question with nothing to edit: actually answer (Gemini free
        # tier when configured), else ask for a video
        if ev.get("text") and settings.telegram_ready:
            from .chat import answer
            reply = answer(ev["text"])
            await tg.send_text(chat_id, reply or convo.ASK_VIDEO)
            return {"answered": bool(reply)}
        if settings.telegram_ready:
            await tg.send_text(chat_id, convo.ASK_VIDEO)
        return {"waiting_for": "video"}
    return {"ignored": True}

@app.post("/telegram-webhook")
async def telegram_webhook(req: Request):
    import os
    from .telegram import parse_update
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
    return await handle_telegram_event(ev)

def _tg_progress(chat_id: str):
    """Sync callback factory usable from the pipeline thread: schedules Hebrew
    progress messages on the event loop."""
    loop = asyncio.get_event_loop()
    from . import conversation as convo
    from .telegram import TelegramClient
    tg = TelegramClient()
    msgs = {"transcribe": convo.PROGRESS_TRANSCRIBING, "edit": convo.PROGRESS_EDITING, "qc": convo.PROGRESS_QC}
    def cb(stage: str):
        if settings.telegram_ready and stage in msgs:
            loop.call_soon_threadsafe(lambda: asyncio.create_task(tg.send_text(chat_id, msgs[stage])))
    return cb

async def _process_tg(chat_id: str, video: Path, ev: dict):
    from .security import JobJournal
    from . import conversation as convo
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
            await tg.send_text(chat_id, convo.WORKING)
        result = await asyncio.to_thread(run_edit, video, instruction, Path(settings.data_dir), None, _tg_progress(chat_id))
        _last_project[chat_id] = result["project"]
        _save_chat_state(chat_id, last_project=str(result["project"]))
        if settings.telegram_ready:
            if result["qc_passed"]:
                out = Path(result["output"])
                big = out.stat().st_size > 45 * 1024 * 1024  # cloud sendVideo caps at 50MB
                await tg.send_video(chat_id, out, caption=convo.DONE_CAPTION, as_document=big)
            else:
                await tg.send_text(chat_id, convo.QC_FAILED.format(failures="; ".join(result["failures"][:3])))
        journal.write(job_id, "done" if result["qc_passed"] else "qc_failed")
    except Exception as e:
        from .planner import UnsupportedInstruction
        if isinstance(e, UnsupportedInstruction):
            journal.write(job_id, "unsupported", {"instruction": str(e)[:120]})
            if settings.telegram_ready:
                await tg.send_text(chat_id, convo.UNSUPPORTED)
            return
        journal.write(job_id, "failed", {"error": str(e)[:300]})
        if settings.telegram_ready:
            await tg.send_text(chat_id, convo.FAILED)

async def _process_tg_learn_style(chat_id: str, video: Path, ev: dict):
    """Learn the editing style from a reference video (offline analysis) and
    save it as the standing default recipe used by future edits."""
    from .security import JobJournal
    from . import conversation as convo
    from .telegram import TelegramClient
    from .reference import learn_reference_offline
    tg = TelegramClient()
    job_id = f"tg-style-{ev.get('message_id', 'job')}"
    journal = JobJournal(Path(settings.data_dir))
    journal.write(job_id, "running", {"chat": chat_id, "kind": "style-learn"})
    try:
        def _learn():
            return learn_reference_offline(video, Path(settings.data_dir) / "prefs", "default")
        recipe = await asyncio.to_thread(_learn)
        if settings.telegram_ready:
            pacing_he = {"fast": "מהיר", "medium": "בינוני", "slow": "רגוע"}.get(recipe.pacing, recipe.pacing)
            await tg.send_text(chat_id, convo.LEARNED_STYLE.format(
                pacing=pacing_he, avg=recipe.avg_shot_seconds, cuts=recipe.cut_rate_per_minute))
        journal.write(job_id, "done", {"recipe": recipe.name, "pacing": recipe.pacing})
    except Exception as e:
        journal.write(job_id, "failed", {"error": str(e)[:300]})
        if settings.telegram_ready:
            await tg.send_text(chat_id, convo.STYLE_LEARN_FAILED)

async def _process_tg_revision(chat_id: str, project_dir: Path, ev: dict):
    from .security import JobJournal
    from . import conversation as convo
    from .telegram import TelegramClient
    from .pipeline import run_edit_revision
    tg = TelegramClient()
    job_id = f"tg-rev-{ev.get('message_id', 'job')}"
    journal = JobJournal(Path(settings.data_dir))
    journal.write(job_id, "running", {"chat": chat_id, "revision_of": str(project_dir)})
    try:
        instruction = ev.get("text", "")
        if ev.get("media") == "audio":
            voice = Path(settings.data_dir) / "inbox" / f"{job_id}.ogg"
            await tg.download_file(ev["file_id"], voice)
            from .transcribe import transcribe
            instruction = transcribe(voice, settings.whisper_model, settings.whisper_compute).text
        if settings.telegram_ready:
            await tg.send_text(chat_id, convo.REVISION_START)
        result = await asyncio.to_thread(run_edit_revision, project_dir, instruction, Path(settings.data_dir))
        if settings.telegram_ready:
            if result["qc_passed"]:
                out = Path(result["output"])
                big = out.stat().st_size > 45 * 1024 * 1024
                await tg.send_video(chat_id, out, caption=convo.DONE_CAPTION, as_document=big)
            else:
                await tg.send_text(chat_id, convo.QC_FAILED.format(failures="; ".join(result["failures"][:3])))
        journal.write(job_id, "done" if result["qc_passed"] else "qc_failed")
    except Exception as e:
        from .planner import UnsupportedInstruction
        if isinstance(e, UnsupportedInstruction):
            journal.write(job_id, "unsupported", {"instruction": str(e)[:120]})
            if settings.telegram_ready:
                await tg.send_text(chat_id, convo.UNSUPPORTED)
            return
        journal.write(job_id, "failed", {"error": str(e)[:300]})
        if settings.telegram_ready:
            await tg.send_text(chat_id, convo.FAILED)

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
