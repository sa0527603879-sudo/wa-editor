"""Telegram client: webhook intake + media download + delivery.
Bot token comes from env only — never hardcoded, never logged, never sent in chat.
api_base is configurable: the official cloud API (default) or a LOCAL Bot API
server (http://127.0.0.1:8081) which raises download/upload limits from
20MB/50MB to unlimited/2000MB (https://core.telegram.org/bots/features)."""
from pathlib import Path
import httpx
from .config import settings
from .security import check_media_url

class TelegramClient:
    def __init__(self):
        self.token = settings.telegram_token
        # e.g. https://api.telegram.org or http://127.0.0.1:8081 (local Bot API server)
        self.base = settings.telegram_api_base.rstrip("/")

    def _api(self, method: str) -> str:
        return f"{self.base}/bot{self.token}/{method}"

    def _file_url(self, file_path: str) -> str:
        return f"{self.base}/file/bot{self.token}/{file_path}"

    async def get_file_path(self, file_id: str) -> str:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.get(self._api("getFile"), params={"file_id": file_id})
            r.raise_for_status()
            return r.json()["result"]["file_path"]

    def _is_local_server(self) -> bool:
        return self.base.startswith("http://127.0.0.1") or self.base.startswith("http://localhost")

    async def download_file(self, file_id: str, out_path: Path) -> Path:
        file_path = await self.get_file_path(file_id)
        # Local Bot API server quirk: getFile may return an ABSOLUTE path on the
        # server's own filesystem. Read it directly (only for our loopback
        # server; never treat cloud API responses as local paths).
        if file_path.startswith("/") and self._is_local_server():
            src = Path(file_path).resolve()
            if not src.exists():
                raise RuntimeError("local bot api returned a missing file path")
            import shutil
            out_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, out_path)
            return out_path
        if file_path.startswith("/"):
            raise RuntimeError("unexpected absolute file_path from non-local bot api")
        url = self._file_url(file_path)
        if self.base.startswith("https://api.telegram.org"):
            check_media_url(url)  # SSRF guard for the cloud path; local server is loopback
        async with httpx.AsyncClient(timeout=600) as c:
            async with c.stream("GET", url) as resp:
                resp.raise_for_status()
                with open(out_path, "wb") as f:
                    async for chunk in resp.aiter_bytes(1 << 20):
                        f.write(chunk)
        return out_path

    async def send_text(self, chat_id, text: str):
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(self._api("sendMessage"), json={"chat_id": chat_id, "text": text})
            r.raise_for_status()

    async def send_video(self, chat_id, path: Path, caption: str = "", as_document: bool = False):
        # as_document preserves original quality (no client-side recompression)
        method = "sendDocument" if as_document else "sendVideo"
        async with httpx.AsyncClient(timeout=600) as c:
            with open(path, "rb") as f:
                r = await c.post(self._api(method),
                                 data={"chat_id": str(chat_id), "caption": caption},
                                 files={("document" if as_document else "video"): (path.name, f, "video/mp4")})
            r.raise_for_status()

def parse_update(payload: dict):
    """Extract (chat_id, message_id, media, file_id, text) from a Telegram update.
    Returns None for anything we do not handle (edits, channels, stickers...)."""
    msg = payload.get("message")
    if not isinstance(msg, dict):
        return None
    chat_id = msg.get("chat", {}).get("id")
    message_id = msg.get("message_id")
    if chat_id is None or message_id is None:
        return None
    base = {"chat_id": chat_id, "message_id": str(message_id),
            "chat_type": msg.get("chat", {}).get("type", ""),
            "sender_id": (msg.get("from") or {}).get("id"),
            "sender_is_bot": bool((msg.get("from") or {}).get("is_bot", False)),
            "forwarded": any(k in msg for k in ("forward_origin", "forward_from", "forward_from_chat"))}
    if "video" in msg:
        return {**base, "media": "video", "file_id": msg["video"]["file_id"]}
    doc = msg.get("document")
    if doc and str(doc.get("mime_type", "")).startswith("video/"):
        return {**base, "media": "video", "file_id": doc["file_id"]}
    if "voice" in msg:
        return {**base, "media": "audio", "file_id": msg["voice"]["file_id"]}
    if "audio" in msg:
        return {**base, "media": "audio", "file_id": msg["audio"]["file_id"]}
    if "text" in msg:
        return {**base, "media": None, "text": msg["text"]}
    return None


def is_authorized(ev: dict) -> bool:
    """Owner-only gate, FAIL CLOSED: the owner id must be configured, the chat
    must be a private chat, and both the chat id and the sender id must equal
    the owner. Groups, channels, other users and bots are all refused."""
    owner = str(settings.telegram_editor_chat_id or "").strip()
    if not owner:
        return False
    return (str(ev.get("chat_id")) == owner and str(ev.get("sender_id")) == owner
            and ev.get("chat_type") == "private" and not ev.get("sender_is_bot"))


def log_denied(ev: dict):
    """Audit trail for refused updates: ids and kind only, never message content."""
    import json, time
    try:
        p = Path(settings.data_dir) / "denied-telegram.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "chat_id": ev.get("chat_id"),
                                "chat_type": ev.get("chat_type"), "sender_id": ev.get("sender_id"),
                                "kind": ev.get("media") or ("text" if "text" in ev else "other")}) + "\n")
    except Exception:
        pass
