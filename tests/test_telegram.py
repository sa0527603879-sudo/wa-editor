"""Telegram adapter: update parsing and URL construction. No network."""
import os, pytest

@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:ABC")
    monkeypatch.setenv("TELEGRAM_API_BASE", "https://api.telegram.org")
    # reload settings-dependent module state
    from app import config
    monkeypatch.setattr(config.settings, "telegram_token", "123:ABC")
    monkeypatch.setattr(config.settings, "telegram_api_base", "https://api.telegram.org")
    yield

def _tg():
    from app.telegram import TelegramClient
    return TelegramClient()

def test_api_urls_cloud():
    c = _tg()
    assert c._api("getFile") == "https://api.telegram.org/bot123:ABC/getFile"
    assert c._file_url("videos/f.mp4") == "https://api.telegram.org/file/bot123:ABC/videos/f.mp4"

def test_api_urls_local_server(monkeypatch):
    from app import config
    monkeypatch.setattr(config.settings, "telegram_api_base", "http://127.0.0.1:8081")
    c = _tg()
    assert c._api("sendVideo") == "http://127.0.0.1:8081/bot123:ABC/sendVideo"

def test_parse_video_message():
    from app.telegram import parse_update
    ev = parse_update({"message": {"message_id": 5, "chat": {"id": 42},
                                   "video": {"file_id": "F1", "mime_type": "video/mp4"}}})
    assert {k: ev[k] for k in ("chat_id","message_id","media","file_id")} == {"chat_id": 42, "message_id": "5", "media": "video", "file_id": "F1"}

def test_parse_video_document():
    from app.telegram import parse_update
    ev = parse_update({"message": {"message_id": 6, "chat": {"id": 42},
                                   "document": {"file_id": "F2", "mime_type": "video/quicktime"}}})
    assert ev["media"] == "video" and ev["file_id"] == "F2"

def test_parse_non_video_document_ignored():
    from app.telegram import parse_update
    assert parse_update({"message": {"message_id": 6, "chat": {"id": 42},
                                     "document": {"file_id": "F3", "mime_type": "application/pdf"}}}) is None

def test_parse_voice():
    from app.telegram import parse_update
    ev = parse_update({"message": {"message_id": 7, "chat": {"id": 42},
                                   "voice": {"file_id": "V1"}}})
    assert ev["media"] == "audio" and ev["file_id"] == "V1"

def test_parse_text():
    from app.telegram import parse_update
    ev = parse_update({"message": {"message_id": 8, "chat": {"id": 42}, "text": "ערוך לי"}})
    assert {k: ev[k] for k in ("chat_id","message_id","media","text")} == {"chat_id": 42, "message_id": "8", "media": None, "text": "ערוך לי"}

def test_parse_ignores_edits_and_channels():
    from app.telegram import parse_update
    assert parse_update({"edited_message": {"message_id": 1, "chat": {"id": 1}}}) is None
    assert parse_update({"channel_post": {"message_id": 1, "chat": {"id": 1}}}) is None
    assert parse_update({}) is None

def test_local_absolute_path_copied(tmp_path, monkeypatch):
    import asyncio
    from app import config
    monkeypatch.setattr(config.settings, "telegram_api_base", "http://127.0.0.1:8081")
    c = _tg()
    monkeypatch.setattr(c, "get_file_path", lambda fid: _async(str(tmp_path / "srv" / "v.mp4")))
    (tmp_path / "srv").mkdir(); (tmp_path / "srv" / "v.mp4").write_bytes(b"data")
    out = tmp_path / "out" / "v.mp4"
    asyncio.run(c.download_file("F", out))
    assert out.read_bytes() == b"data"

def test_absolute_path_from_cloud_rejected(monkeypatch):
    import asyncio
    c = _tg()  # cloud base from fixture
    monkeypatch.setattr(c, "get_file_path", lambda fid: _async("/etc/passwd"))
    with pytest.raises(RuntimeError):
        asyncio.run(c.download_file("F", __import__("pathlib").Path("/tmp/x")))

async def _async(v):
    return v
