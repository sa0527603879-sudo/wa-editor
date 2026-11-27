"""Telegram webhook route: secret verification, owner allowlist, idempotency.
No network: the TelegramClient is stubbed; the pipeline thread is stubbed."""
import os, pytest
from pathlib import Path
from fastapi.testclient import TestClient

class StubTG:
    def __init__(self):
        self.sent = []
        self.downloads = []
    async def download_file(self, file_id, out_path):
        self.downloads.append(file_id)
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"fake-video")
        return out_path
    async def send_text(self, chat_id, text):
        self.sent.append((str(chat_id), text))
    async def send_video(self, chat_id, path, caption="", as_document=False):
        self.sent.append((str(chat_id), "video:" + Path(path).name))

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "s3cret")
    monkeypatch.setenv("TELEGRAM_EDITOR_CHAT_ID", "42")
    from app import config
    monkeypatch.setattr(config.settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(config.settings, "telegram_editor_chat_id", "42")
    monkeypatch.setattr(config.settings, "telegram_token", "")  # sends gated off
    import app.telegram as tgmod
    stub = StubTG()
    monkeypatch.setattr(tgmod, "TelegramClient", lambda: stub)
    import app.main as main
    monkeypatch.setattr(main, "_pending_video", {})
    started = []
    async def fake_process(chat_id, video, ev):
        started.append((chat_id, ev.get("text"), ev.get("media")))
    monkeypatch.setattr(main, "_process_tg", fake_process)  # route test, not pipeline (e2e covers that)
    # stub TelegramClient inside main's local import path too
    import app.main
    main_tg = type(main)
    monkeypatch.setattr("app.telegram.TelegramClient", lambda: stub)
    from app.main import app
    yield TestClient(app), stub

def test_bad_secret_rejected(client):
    c, stub = client
    r = c.post("/telegram-webhook", json={"message": {"message_id": 1, "chat": {"id": 42, "type": "private"}, "from": {"id": 42}, "text": "hi"}},
               headers={"x-telegram-bot-api-secret-token": "wrong"})
    assert r.json() == {"ignored": "bad secret"}
    assert stub.sent == []

def test_missing_secret_rejected(client):
    c, _ = client
    r = c.post("/telegram-webhook", json={"message": {"message_id": 1, "chat": {"id": 42, "type": "private"}, "from": {"id": 42}, "text": "hi"}})
    assert r.json() == {"ignored": "bad secret"}

def test_foreign_chat_ignored(client):
    c, stub = client
    r = c.post("/telegram-webhook", json={"message": {"message_id": 2, "chat": {"id": 999},
                                                      "video": {"file_id": "F"}}},
               headers={"x-telegram-bot-api-secret-token": "s3cret"})
    assert r.json() == {"ignored": "not authorized"}
    assert stub.downloads == []

def test_video_then_text_pairing(client):
    c, stub = client
    h = {"x-telegram-bot-api-secret-token": "s3cret"}
    r = c.post("/telegram-webhook", json={"message": {"message_id": 3, "chat": {"id": 42, "type": "private"}, "from": {"id": 42},
                                                      "video": {"file_id": "F1"}}}, headers=h)
    assert r.json() == {"received": "video"}
    assert stub.downloads == ["F1"]
    r = c.post("/telegram-webhook", json={"message": {"message_id": 4, "chat": {"id": 42, "type": "private"}, "from": {"id": 42},
                                                      "text": "ערוך עם כתוביות"}}, headers=h)
    assert r.json() == {"started": True}

def test_text_without_video_waits(client):
    c, stub = client
    h = {"x-telegram-bot-api-secret-token": "s3cret"}
    r = c.post("/telegram-webhook", json={"message": {"message_id": 5, "chat": {"id": 42, "type": "private"}, "from": {"id": 42},
                                                      "text": "ערוך"}}, headers=h)
    assert r.json() == {"waiting_for": "video"}

def test_duplicate_message_ignored(client):
    c, stub = client
    h = {"x-telegram-bot-api-secret-token": "s3cret"}
    payload = {"message": {"message_id": 6, "chat": {"id": 42, "type": "private"}, "from": {"id": 42}, "video": {"file_id": "F2"}}}
    assert c.post("/telegram-webhook", json=payload, headers=h).json() == {"received": "video"}
    assert c.post("/telegram-webhook", json=payload, headers=h).json() == {"ignored": "duplicate"}
    assert stub.downloads == ["F2"]  # downloaded once only

def test_revision_after_completed_project(client, monkeypatch):
    c, stub = client
    import app.main as main
    revised = []
    async def fake_rev(chat_id, project_dir, ev):
        revised.append((chat_id, str(project_dir), ev.get("text")))
    monkeypatch.setattr(main, "_process_tg_revision", fake_rev)
    monkeypatch.setattr(main, "_last_project", {"42": "/data/projects/edit-1"})
    h = {"x-telegram-bot-api-secret-token": "s3cret"}
    r = c.post("/telegram-webhook", json={"message": {"message_id": 9, "chat": {"id": 42, "type": "private"}, "from": {"id": 42},
                                                      "text": "תקצר את הפתיח"}}, headers=h)
    assert r.json() == {"started": "revision"}

def test_freeform_question_answered(client, monkeypatch):
    c, stub = client
    from app import config
    monkeypatch.setattr(config.settings, "telegram_token", "t")  # telegram_ready
    monkeypatch.setattr("app.chat.answer", lambda q: "אני עורך וידאו עם כתוביות בעברית.")
    h = {"x-telegram-bot-api-secret-token": "s3cret"}
    r = c.post("/telegram-webhook", json={"message": {"message_id": 10, "chat": {"id": 42, "type": "private"}, "from": {"id": 42},
                                                      "text": "מי זה אלברט איינשטיין?"}}, headers=h)
    assert r.json() == {"answered": True}
    assert stub.sent[-1][1] == "אני עורך וידאו עם כתוביות בעברית."

def test_freeform_falls_back_when_no_key(client, monkeypatch):
    c, stub = client
    from app import config
    monkeypatch.setattr(config.settings, "telegram_token", "t")
    monkeypatch.setattr("app.chat.answer", lambda q: "")  # no key / failure
    from app import conversation as convo
    h = {"x-telegram-bot-api-secret-token": "s3cret"}
    r = c.post("/telegram-webhook", json={"message": {"message_id": 11, "chat": {"id": 42, "type": "private"}, "from": {"id": 42},
                                                      "text": "ערוך לי משהו"}}, headers=h)
    assert r.json() == {"answered": False}
    assert stub.sent[-1][1] == convo.ASK_VIDEO
