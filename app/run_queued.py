"""Supervisor entry: python -m app.run_queued <job_id>
Runs one approved queued job. Needs a valid per-run claim (fails closed) and
the provider key in THIS process env only. Sends the result to the owner chat."""
import asyncio, sys
from pathlib import Path
from . import queue
from .config import settings

async def main(jid: str):
    from . import main as m
    job = queue.load(settings.data_dir, jid)
    if job["status"] != "approved_waiting":
        raise SystemExit(f"job {jid} is {job['status']}, not runnable")
    if job["provider"] == "claude":
        from . import claim
        if not (job.get("approval") or {}).get("yes_text"):  # the owner's recorded one-shot yes must travel with the job
            raise SystemExit(f"job {jid}: no recorded owner approval; left approved_waiting")
        if claim.peek(settings.data_dir) is None:  # fail BEFORE any transcription work
            raise SystemExit(f"job {jid}: no valid per-run claim; left approved_waiting")
        import time
        if time.time() - float(job.get("created", 0)) > 6 * 3600 and not job.get("reconfirmed"):
            raise SystemExit(f"job {jid}: older than 6h, needs owner reconfirmation of current intent/cap; left approved_waiting")
    queue.set_status(settings.data_dir, jid, "running")
    ev = {"chat_id": job["chat_id"], "message_id": jid, "text": job["instruction"], "provider": job["provider"]}
    try:
        if job.get("video"):
            await m._process_tg(job["chat_id"], Path(job["video"]), ev)
        else:
            await m._process_tg_revision(job["chat_id"], Path(job["project"]), ev)
        queue.set_status(settings.data_dir, jid, "finished")
    except BaseException as e:
        queue.set_status(settings.data_dir, jid, "failed", error=str(e)[:200])
        raise

async def notify_delay(jid: str):
    """Once per job: tell the owner the supervised check is taking longer. Idempotent."""
    job = queue.load(settings.data_dir, jid)
    if job["status"] != "approved_waiting" or job.get("delay_notice_sent"):
        return False
    from .telegram import TelegramClient
    if settings.telegram_ready:
        await TelegramClient().send_text(job["chat_id"], "האימות המפוקח עדיין לא הסתיים, הבקשה נשארת בתור ולא בוצע ולא חויב דבר. אשלח את התוצאה כאן כשתרוץ.")
    queue.set_status(settings.data_dir, jid, "approved_waiting", delay_notice_sent=True)
    return True

if __name__ == "__main__":
    if sys.argv[1] == "--notify-delay":
        asyncio.run(notify_delay(sys.argv[2]))
    else:
        asyncio.run(main(sys.argv[1]))
