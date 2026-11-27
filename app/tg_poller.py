"""Polling mode for the Telegram bot: getUpdates long-poll, no public URL or
TLS needed — the bot can run before any server domain exists. Same handler as
the webhook. Run: python -m app.tg_poller"""
import asyncio
import httpx
from pathlib import Path
from .config import settings
from .telegram import parse_update
from .security import Idempotency

async def poll():
    from .main import handle_telegram_event  # shared logic with the webhook
    base = settings.telegram_api_base.rstrip("/")
    token = settings.telegram_token
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN not set")
    idem = Idempotency(Path(settings.data_dir))
    offset = 0
    async with httpx.AsyncClient(timeout=40) as c:
        while True:
            try:
                r = await c.get(f"{base}/bot{token}/getUpdates",
                                params={"offset": offset, "timeout": 30,
                                        "allowed_updates": '["message"]'})
                r.raise_for_status()
                for upd in r.json().get("result", []):
                    offset = upd["update_id"] + 1
                    ev = parse_update(upd)
                    if not ev or not idem.is_new(f"tg-{ev['message_id']}"):
                        continue
                    await handle_telegram_event(ev)
            except Exception as e:
                import logging
                logging.getLogger("wa-editor").warning("poll error: %s", str(e)[:200])
                await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(poll())
