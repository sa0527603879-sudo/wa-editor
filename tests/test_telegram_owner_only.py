import asyncio
from app.config import settings
from app.telegram import parse_update, is_authorized
import app.main as m

OWNER = "8589910216"


def _upd(chat_id=int(OWNER), from_id=int(OWNER), ctype="private", **extra):
    msg = {"message_id": 7, "chat": {"id": chat_id, "type": ctype}, "from": {"id": from_id, "is_bot": False}, "text": "שלום"}
    msg.update(extra)
    return {"update_id": 1, "message": msg}


def test_owner_private_allowed(monkeypatch):
    monkeypatch.setattr(settings, "telegram_editor_chat_id", OWNER)
    assert is_authorized(parse_update(_upd()))


def test_other_user_private_denied(monkeypatch):
    monkeypatch.setattr(settings, "telegram_editor_chat_id", OWNER)
    assert not is_authorized(parse_update(_upd(chat_id=111, from_id=111)))


def test_group_with_owner_sender_denied(monkeypatch):
    monkeypatch.setattr(settings, "telegram_editor_chat_id", OWNER)
    assert not is_authorized(parse_update(_upd(chat_id=-100123, from_id=int(OWNER), ctype="supergroup")))


def test_owner_chat_but_other_sender_denied(monkeypatch):
    monkeypatch.setattr(settings, "telegram_editor_chat_id", OWNER)
    assert not is_authorized(parse_update(_upd(from_id=222)))


def test_unconfigured_owner_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "telegram_editor_chat_id", "")
    assert not is_authorized(parse_update(_upd()))


def test_handler_denies_and_logs_without_download(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "telegram_editor_chat_id", OWNER)
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    upd = _upd(chat_id=333, from_id=333)
    upd["message"].pop("text"); upd["message"]["video"] = {"file_id": "x"}
    ev = parse_update(upd)
    res = asyncio.run(m.handle_telegram_event(ev))
    assert res == {"ignored": "not authorized"}
    log = (tmp_path / "denied-telegram.jsonl").read_text()
    assert "333" in log and "video" in log and "שלום" not in log
    assert not (tmp_path / "inbox").exists()
