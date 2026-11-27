"""GreenAPI client: webhook intake + media download + delivery.
Instance and token come from env only — never hardcoded, never logged."""
from pathlib import Path
import httpx
from .config import settings
from .security import check_media_url

class GreenApiClient:
    def __init__(self):
        self.inst = settings.greenapi_instance
        self.token = settings.greenapi_token
        self.api = settings.greenapi_api_url
        self.media = settings.greenapi_media_url

    def _url(self, method: str, base: str = None) -> str:
        return f"{base or self.api}/waInstance{self.inst}/{method}/{self.token}"

    async def download_file(self, chat_id: str, message_id: str, out_path: Path) -> Path:
        async with httpx.AsyncClient(timeout=300) as c:
            r = await c.post(self._url("downloadFile"), json={"chatId": chat_id, "idMessage": message_id})
            r.raise_for_status()
            link = r.json()["downloadUrl"]
            check_media_url(link)
            async with c.stream("GET", link) as resp:
                resp.raise_for_status()
                with open(out_path, "wb") as f:
                    async for chunk in resp.aiter_bytes(1 << 20):
                        f.write(chunk)
        return out_path

    async def send_text(self, chat_id: str, text: str):
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(self._url("sendMessage"), json={"chatId": chat_id, "message": text})
            r.raise_for_status()

    async def send_file(self, chat_id: str, path: Path, caption: str = ""):
        async with httpx.AsyncClient(timeout=300) as c:
            with open(path, "rb") as f:
                r = await c.post(self._url("sendFileByUpload", base=self.media),
                                 data={"chatId": chat_id, "caption": caption, "fileName": path.name},
                                 files={"file": (path.name, f, "video/mp4")})
            r.raise_for_status()

def parse_webhook(payload: dict):
    """Extract (chat_id, message_id, media_type, text) from an incoming webhook."""
    if payload.get("typeWebhook") != "incomingMessageReceived":
        return None
    msg = payload.get("messageData", {})
    sender = payload.get("senderData", {})
    chat_id = sender.get("chatId", "")
    message_id = payload.get("idMessage", "")
    t = msg.get("typeMessage")
    if t in ("videoMessage",):
        d = msg.get("fileMessageData") or msg.get("videoMessageData") or {}
        return {"chat_id": chat_id, "message_id": message_id, "media": "video", "download_id": d.get("idMessage", message_id)}
    if t in ("audioMessage", "voiceMessage"):
        d = msg.get("fileMessageData") or msg.get("audioMessageData") or {}
        return {"chat_id": chat_id, "message_id": message_id, "media": "audio", "download_id": d.get("idMessage", message_id)}
    if t == "textMessage":
        return {"chat_id": chat_id, "message_id": message_id, "media": None,
                "text": msg.get("textMessageData", {}).get("textMessage", "")}
    return None
