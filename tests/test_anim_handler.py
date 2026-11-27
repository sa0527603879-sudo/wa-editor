"""Full-handler tests with captured transport. No network, no real Telegram output."""
import asyncio
from app.config import settings
from app.telegram import parse_update
import app.main as m, app.anim_bot as ab, app.telegram as tgmod

OWNER = "8589910216"
TEXT = "אנימציה: סרטון על עסק\nתסריט: העסק גדל. תתחיל."

class Cap:
    sent = []
    def __init__(self, *a, **k): pass
    async def send_text(self, chat, text, **k): Cap.sent.append(("text", chat, text))
    async def send_video(self, chat, path, caption="", **k): Cap.sent.append(("video", chat, str(path), caption))
    async def download_file(self, *a, **k): raise AssertionError("no download expected")

def _ev(text=TEXT, chat=int(OWNER), frm=int(OWNER), mid=11):
    return parse_update({"update_id": mid, "message": {"message_id": mid, "chat": {"id": chat, "type": "private"},
                         "from": {"id": frm, "is_bot": False}, "text": text}})

def _setup(monkeypatch, tmp_path, enabled, log):
    Cap.sent = []; calls = []
    monkeypatch.setattr(settings, "telegram_editor_chat_id", OWNER)
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(type(settings), "telegram_ready", property(lambda self: True), raising=False)
    monkeypatch.setattr(tgmod, "TelegramClient", Cap)
    if enabled: monkeypatch.setenv("ANIM_BOT_ENABLED", "1")
    else: monkeypatch.delenv("ANIM_BOT_ENABLED", raising=False)
    def fake_run(req, scr, dd): calls.append((req, scr)); return log
    monkeypatch.setattr(ab, "run", fake_run)
    return calls

async def _drive(*evs):
    out = [await m.handle_telegram_event(e) for e in evs]
    await asyncio.sleep(0.3)
    return out

def test_flag_off_ignores_format(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path, False, {})
    res = asyncio.run(_drive(_ev()))
    assert calls == [] and res[0].get("started") != "animation"

def test_unauthorized_never_runs(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path, True, {})
    res = asyncio.run(_drive(_ev(chat=333, frm=333)))
    assert calls == [] and res[0] == {"ignored": "not authorized"} and Cap.sent == []

def test_mismatch_withholds_video(monkeypatch, tmp_path):
    log = {"captions_verified_exact": False, "audio_vs_script": {"mismatches": [{"script": "העסק", "heard": "ההישג"}]}}
    calls = _setup(monkeypatch, tmp_path, True, log)
    asyncio.run(_drive(_ev()))
    assert len(calls) == 1 and [x[0] for x in Cap.sent] == ["text"] and "ההישג" in Cap.sent[0][2]

def test_verified_sends_video_with_attribution(monkeypatch, tmp_path):
    log = {"captions_verified_exact": True, "out": "/tmp/x.mp4", "caption": ab.ATTRIBUTION}
    _setup(monkeypatch, tmp_path, True, log)
    asyncio.run(_drive(_ev()))
    assert Cap.sent[0][0] == "video" and "CC BY 4.0" in Cap.sent[0][3] and Cap.sent[0][1] == OWNER

def test_duplicate_message_runs_once(monkeypatch, tmp_path):
    log = {"captions_verified_exact": True, "out": "/tmp/x.mp4", "caption": ""}
    calls = _setup(monkeypatch, tmp_path, True, log)
    res = asyncio.run(_drive(_ev(mid=21), _ev(mid=21)))
    assert len(calls) == 1 and res[1] == {"ignored": "duplicate animation request"}

def test_run_failure_reports_without_crash(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, True, {})
    monkeypatch.setattr(ab, "run", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    asyncio.run(_drive(_ev()))
    assert Cap.sent[0][0] == "text" and "נכשלה" in Cap.sent[0][2]
