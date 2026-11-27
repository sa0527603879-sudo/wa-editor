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
    if not expected or secret != expected:
        return {"ignored": "bad secret"}  # legacy WhatsApp webhook: off unless a secret is configured
    payload = await req.json()
    ev = parse_webhook(payload)
    if not ev:
        return {"ignored": True}
    from .security import Idempotency
    from pathlib import Path as _P
    if ev.get("message_id") and not Idempotency(_P(settings.data_dir)).is_new(ev["message_id"]):
        return {"ignored": "duplicate"}
    chat_id = ev["chat_id"]
    if not settings.editor_chat_id or chat_id != settings.editor_chat_id:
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


def _dialog_reply(chat_id: str, text: str, msg_id=None):
    """Model-free conversational handling. Returns a Hebrew reply, or None when
    the message is an edit instruction that the normal pipeline should run."""
    from . import dialog
    from .store import Store
    dd = Path(settings.data_dir)
    st = _load_chat_state(chat_id)
    has_video = bool(st.get("pending_video")) or chat_id in _pending_video
    has_project = bool(st.get("last_project")) or chat_id in _last_project
    state = dialog.provider_state(data_dir=dd)
    standing = dialog.load_standing(dd / "prefs")
    if dialog.has_pending(dd, chat_id):
        ap = dialog.consume(dd, chat_id, text)
        if ap:
            # approval is consumed. Activation of the provider call is a separate
            # gated step (spend gates still apply); report truthfully.
            if state.get(ap["provider"]):
                return ("run", ap["instruction"], ap["provider"])
            if ap.get("queued") and state.get("claude_queueable"):
                from . import queue
                video = st.get("pending_video") or (str(_pending_video[chat_id]) if chat_id in _pending_video else "")
                project = st.get("last_project") or (str(_last_project[chat_id]) if chat_id in _last_project else "")
                use_video = bool(video and Path(video).exists())
                jid = queue.enqueue(dd, chat_id, ap["instruction"], ap["provider"],
                                    video=video if use_video else None, project=None if use_video else project,
                                    approval={"yes_text": text, "yes_telegram_message_id": msg_id, "at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(), "proposal": ap})
                if use_video:
                    _pending_video.pop(chat_id, None); _save_chat_state(chat_id, pending="")
                return f"אושר. הוצאתי לתור ({jid}). אתחיל כשהאימות המפוקח יסתיים ואשלח לך את התוצאה כאן."
            return "קיבלתי את האישור, אבל הספק לא מופעל בשרת כרגע, אז לא בוצע דבר ולא חויב דבר."
        return "ביטלתי את ההצעה. לא בוצע שום דבר בתשלום."
    kind = dialog.classify(text, has_video, has_project)
    if kind in ("yes", "no"):
        return "אין כרגע הצעה ממתינה לאישור, אז לא עשיתי כלום. כתוב מה לעשות עם הסרטון."
    if kind == "standing":
        upd = dialog.parse_standing(text)
        cur = dialog.save_standing(dd / "prefs", upd, Store(dd))
        return dialog.ack_standing(upd, cur)
    if kind in ("status", "capabilities", "greeting", "show_standing"):
        return dialog.small_talk(kind, state, standing)
    if kind == "plan":
        return dialog.plan_text(text, state)
    if kind == "chat" and not (has_video or has_project):
        return None  # falls through to the existing free-form handler
    if kind == "edit":
        d = dialog.dispatch(dialog.apply_standing(text, standing), state)
        if d["provider"] is None:
            return dialog.explain_unsupported(text)
        if d["needs_approval"]:
            return dialog.propose(dd, chat_id, d["provider"], text, d["est_usd"], queued=bool(d.get("queued")))
    return None

def _done_caption(result: dict) -> str:
    from . import dialog, conversation as convo
    f = result.get("fulfillment") or {}
    t = dialog.fulfillment_text(f) if f else ""
    return (t + " " + convo.DONE_CAPTION).strip() if t else convo.DONE_CAPTION

async def handle_telegram_event(ev: dict) -> dict:
    """Shared Telegram logic for webhook and polling modes. Pairing: video then
    instruction; a later instruction revises the last project in the same chat."""
    import asyncio as _aio
    from . import conversation as convo
    from .telegram import TelegramClient
    tg = TelegramClient()
    chat_id = str(ev["chat_id"])
    from .telegram import is_authorized, log_denied
    if not is_authorized(ev):
        log_denied(ev)
        return {"ignored": "not authorized"}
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
    if ev.get("text") and ev.get("media") is None:
        from . import anim_bot
        _ar = anim_bot.parse(ev["text"]) if anim_bot.enabled() else None
        if _ar and not anim_bot.claim_message(settings.data_dir, chat_id, ev.get("message_id")):
            return {"ignored": "duplicate animation request"}
        if _ar:
            async def _anim(req, scr):
                try:
                    log = await _aio.to_thread(anim_bot.run, req, scr, settings.data_dir)
                    path, cap = anim_bot.reply_for(log)
                    if settings.telegram_ready:
                        if path: await tg.send_video(chat_id, Path(path), caption=cap)
                        else: await tg.send_text(chat_id, cap)
                except Exception as e:
                    if settings.telegram_ready: await tg.send_text(chat_id, "יצירת האנימציה נכשלה: " + str(e)[:150])
            _aio.create_task(_anim(*_ar))
            return {"started": "animation"}
        from . import dialog
        from .store import Store
        _pre = _dialog_reply(chat_id, ev["text"], ev.get("message_id"))
        if isinstance(_pre, tuple):  # one-shot approval consumed: run the approved instruction
            ev = {**ev, "text": _pre[1], "provider": _pre[2]}
            _pre = None
            if settings.telegram_ready:
                await tg.send_text(chat_id, "אושר, מריץ פעם אחת.")
            _approved_run = True
        else:
            _approved_run = False
        if _pre is not None:
            if settings.telegram_ready:
                await tg.send_text(chat_id, _pre)
            return {"dialog": True}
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
    if not expected or req.headers.get("x-telegram-bot-api-secret-token", "") != expected:
        return {"ignored": "bad secret"}  # fail closed: no secret configured = webhook off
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
        from . import dialog as _dl
        instruction = _dl.apply_standing(instruction, _dl.load_standing(Path(settings.data_dir) / "prefs"))
        if settings.telegram_ready:
            await tg.send_text(chat_id, convo.WORKING)
        result = await asyncio.to_thread(run_edit, video, instruction, Path(settings.data_dir), None, _tg_progress(chat_id), ev.get("provider", "offline"))
        _last_project[chat_id] = result["project"]
        _save_chat_state(chat_id, last_project=str(result["project"]))
        if settings.telegram_ready:
            if result["qc_passed"]:
                out = Path(result["output"])
                big = out.stat().st_size > 45 * 1024 * 1024  # cloud sendVideo caps at 50MB
                await tg.send_video(chat_id, out, caption=_done_caption(result), as_document=big)
            else:
                await tg.send_text(chat_id, convo.QC_FAILED.format(failures="; ".join(result["failures"][:3])))
        journal.write(job_id, "done" if result["qc_passed"] else "qc_failed")
    except Exception as e:
        from .planner import UnsupportedInstruction
        if isinstance(e, UnsupportedInstruction):
            journal.write(job_id, "unsupported", {"instruction": str(e)[:120]})
            if settings.telegram_ready:
                from . import dialog as _dl2
                await tg.send_text(chat_id, _dl2.explain_unsupported(instruction) + " " + convo.UNSUPPORTED)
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
        from . import dialog as _dl
        instruction = _dl.apply_standing(instruction, _dl.load_standing(Path(settings.data_dir) / "prefs"))
        if settings.telegram_ready:
            await tg.send_text(chat_id, convo.REVISION_START)
        result = await asyncio.to_thread(run_edit_revision, project_dir, instruction, Path(settings.data_dir), ev.get("provider", "offline"))
        if settings.telegram_ready:
            if result["qc_passed"]:
                out = Path(result["output"])
                big = out.stat().st_size > 45 * 1024 * 1024
                await tg.send_video(chat_id, out, caption=_done_caption(result), as_document=big)
            else:
                await tg.send_text(chat_id, convo.QC_FAILED.format(failures="; ".join(result["failures"][:3])))
        journal.write(job_id, "done" if result["qc_passed"] else "qc_failed")
    except Exception as e:
        from .planner import UnsupportedInstruction
        if isinstance(e, UnsupportedInstruction):
            journal.write(job_id, "unsupported", {"instruction": str(e)[:120]})
            if settings.telegram_ready:
                from . import dialog as _dl2
                await tg.send_text(chat_id, _dl2.explain_unsupported(instruction) + " " + convo.UNSUPPORTED)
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
