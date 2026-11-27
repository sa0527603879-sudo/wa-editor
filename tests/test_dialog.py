import asyncio, time
from app import dialog
from app.config import settings
import app.main as m

OFF = {"claude": False, "gemini_paid": False, "offline": True}
CL = {"claude": True, "gemini_paid": False, "offline": True}

def test_classify_basics():
    assert dialog.classify("מה אתה יודע לעשות", False, False) == "capabilities"
    assert dialog.classify("מה המצב", False, False) == "status"
    assert dialog.classify("כן", True, True) == "yes"
    assert dialog.classify("מעכשיו תמיד כתוביות קינטיות", True, False) == "standing"
    assert dialog.classify("תחתוך ל-10 שניות", True, False) == "edit"
    assert dialog.classify("מה קורה עם השמיים", False, False) in ("status", "chat", "greeting")

def test_truthful_offline_state():
    assert "offline מלא" in dialog.describe_state(OFF)
    assert "Claude" in dialog.describe_state(CL)

def test_dispatch():
    assert dialog.dispatch("תחתוך ל-10 שניות, כתוביות", CL)["provider"] == "offline"
    d = dialog.dispatch("תעשה לי משהו מרגש ומקצועי", CL)
    assert d["provider"] == "claude" and d["needs_approval"]
    assert dialog.dispatch("תעשה לי משהו מרגש ומקצועי", OFF)["provider"] is None

def test_approval_one_shot_and_expiry(tmp_path):
    dialog.propose(tmp_path, "1", "claude", "x", 0.3, now=1000)
    assert dialog.consume(tmp_path, "1", "כן", now=1100)["provider"] == "claude"
    assert dialog.consume(tmp_path, "1", "כן", now=1100) is None  # consumed
    dialog.propose(tmp_path, "1", "claude", "x", 0.3, now=1000)
    assert dialog.consume(tmp_path, "1", "כן", now=1000 + 99999) is None  # expired
    dialog.propose(tmp_path, "1", "claude", "x", 0.3, now=1000)
    assert dialog.consume(tmp_path, "1", "תעשה משהו אחר", now=1001) is None  # not a yes
    assert not dialog.has_pending(tmp_path, "1")

def test_standing_styles(tmp_path):
    u = dialog.parse_standing("מעכשיו תמיד כתוביות קינטיות וגם זום")
    assert u == {"kinetic": True, "zoom": True}
    cur = dialog.save_standing(tmp_path, u)
    assert dialog.load_standing(tmp_path) == cur
    out = dialog.apply_standing("תחתוך ל-10 שניות", cur)
    assert "כתוביות קינטיות" in out and "זום" in out
    assert "זום" not in dialog.apply_standing("בלי זום, כתוביות", cur).replace("בלי זום", "")
    assert dialog.parse_standing("תפסיק עם הזום") == {"zoom": False}

def test_plan_and_unsupported_explained():
    t = dialog.plan_text("כתוביות, זום על הפנים", OFF)
    assert "לא אצליח" in t and "לא אבצע ולא אמציא" in t
    assert "לא ביצעתי שום עריכה" in dialog.explain_unsupported("זום על הפנים")

def test_handler_end_to_end(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "telegram_editor_chat_id", "42")
    for k in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    r = m._dialog_reply("42", "מעכשיו תמיד כתוביות קינטיות")
    assert "שמרתי" in r and (tmp_path / "prefs" / "standing-styles.json").exists()
    assert "offline" in m._dialog_reply("42", "מה המצב")
    assert m._dialog_reply("42", "מה קורה") is not None

def test_approval_returns_run_only_when_provider_active(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k"); monkeypatch.setenv("CLAUDE_SPEND_APPROVED", "1")
    from app import claim
    claim.issue(tmp_path, "2026-11-27T14:00:00+02:00")
    dialog.propose(tmp_path, "42", "claude", "משהו מרגש", 0.3)
    assert m._dialog_reply("42", "כן") == ("run", "משהו מרגש", "claude")
    monkeypatch.delenv("CLAUDE_SPEND_APPROVED")
    dialog.propose(tmp_path, "42", "claude", "משהו מרגש", 0.3)
    assert "לא בוצע דבר" in m._dialog_reply("42", "כן")
    assert m._dialog_reply("42", "כן") != ("run", "משהו מרגש")


def test_no_claim_means_claude_inactive(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k"); monkeypatch.setenv("CLAUDE_SPEND_APPROVED", "1")
    assert dialog.provider_state(data_dir=tmp_path)["claude"] is False


def test_explicit_caption_only_overrides_defaults(tmp_path):
    cur = {"kinetic": True, "zoom": True, "no_music": True}
    assert dialog.apply_standing("רק כתוביות", cur) == "רק כתוביות"
    assert dialog.apply_standing("כתוביות בלבד, בלי אפקטים", cur) == "כתוביות בלבד, בלי אפקטים"
    assert "זום" in dialog.apply_standing("תחתוך ל-10 שניות", cur)

def test_defaults_persist_across_restart(tmp_path):
    import subprocess, sys, json
    dialog.save_standing(tmp_path, {"kinetic": True})
    out = subprocess.run([sys.executable, "-c",
        "from app import dialog;import sys;print(dialog.load_standing(sys.argv[1]))", str(tmp_path)],
        capture_output=True, text=True, cwd=str(__import__("pathlib").Path(__file__).parent.parent)).stdout
    assert "'kinetic': True" in out


def test_vague_request_is_not_silently_run_offline():
    ask = "תעשה לי משהו קצבי ומקצועי עם כתוביות, תדגיש את המילים החשובות ותקצר את הרגעים השקטים"
    p = dialog.describe_plan(ask)
    assert not p["offline_ok"] and any("קצבי" in c for c in p["unsupported"])
    assert dialog.dispatch(ask, OFF)["provider"] is None
    assert dialog.dispatch(ask, CL)["needs_approval"]
    assert dialog.describe_plan("ערוך עם כתוביות, תקצר את הרגעים השקטים")["offline_ok"]


def test_handler_routes_vague_ask_to_dialog_not_pipeline(monkeypatch, tmp_path):
    """Regression: the dialog gate must sit in handle_telegram_event itself."""
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "telegram_editor_chat_id", "42")
    monkeypatch.setattr(settings, "telegram_token", "stub")
    sent, started = [], []
    class S:
        async def send_text(self, c, t): sent.append(t)
        async def download_file(self, f, d):
            from pathlib import Path
            Path(d).parent.mkdir(parents=True, exist_ok=True); Path(d).write_bytes(b"x")
    import app.telegram as T
    monkeypatch.setattr(T, "TelegramClient", S)
    async def fp(*a, **k): started.append(a)
    monkeypatch.setattr(m, "_process_tg", fp)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    def ev(**kw):
        b = {"chat_id": "42", "message_id": "1", "chat_type": "private", "sender_id": 42, "sender_is_bot": False, "media": None}
        b.update(kw); return b
    async def go():
        await m.handle_telegram_event(ev(media="video", file_id="x", message_id="1"))
        r = await m.handle_telegram_event(ev(text="תעשה לי משהו קצבי ומקצועי", message_id="2"))
        return r
    monkeypatch.setattr(settings, "telegram_editor_chat_id", "42")
    r = asyncio.run(go())
    assert r == {"dialog": True} and started == [] and "לא ביצעתי שום עריכה" in sent[-1]


def test_stray_yes_is_not_an_edit(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    r = m._dialog_reply("42", "כן")
    assert isinstance(r, str) and "אין כרגע הצעה" in r
