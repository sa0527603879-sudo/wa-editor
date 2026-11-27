import asyncio
from pathlib import Path
from app import queue, dialog, claim
from app.config import settings
import app.main as m

def test_queue_roundtrip(tmp_path):
    jid = queue.enqueue(tmp_path, "42", "x", "claude", video="/v.mp4")
    assert [j["id"] for j in queue.pending(tmp_path)] == [jid]
    queue.set_status(tmp_path, jid, "running")
    assert queue.pending(tmp_path) == []

def test_queueable_flow_requires_yes_then_enqueues(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setenv("CLAUDE_QUEUE_ENABLED", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    v = tmp_path / "inbox" / "tg-1.mp4"; v.parent.mkdir(); v.write_bytes(b"x")
    m._save_chat_state("42", pending=str(v))
    r = m._dialog_reply("42", "תעשה לי משהו קצבי ומקצועי")
    assert "תור" in r and queue.pending(tmp_path) == []          # proposal only, nothing queued yet
    r2 = m._dialog_reply("42", "כן")
    jobs = queue.pending(tmp_path)
    assert len(jobs) == 1 and jobs[0]["video"] == str(v) and "תור" in r2
    assert m._load_chat_state("42")["pending_video"] == ""
    assert m._dialog_reply("42", "כן").startswith("אין כרגע הצעה")  # approval was one-shot

def test_queued_job_cannot_run_without_claim(monkeypatch, tmp_path):
    import pytest
    from app.pipeline import _claude_plan
    monkeypatch.setattr(settings, "anthropic_key", "k"); monkeypatch.setattr(settings, "claude_spend_approved", True)
    monkeypatch.setattr(settings, "claude_credit_scope", "promotional-only")
    monkeypatch.setattr(settings, "claude_promo_expires_at", "2999-01-01T00:00:00+00:00")
    from datetime import datetime, timezone
    monkeypatch.setattr(settings, "claude_balance_verified_at", datetime.now(timezone.utc).isoformat())
    from app.library import Library
    from app.transcribe import Transcript
    with pytest.raises(RuntimeError):
        _claude_plan("p", 10.0, Transcript(language="he", segments=[]), "x", Library(Path(__file__).parent.parent / "library"), [], None, tmp_path)


def test_worker_refuses_before_any_work_without_claim(monkeypatch, tmp_path):
    import pytest
    from app import run_queued
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    jid = queue.enqueue(tmp_path, "42", "x", "claude", video=str(tmp_path / "nope.mp4"))
    with pytest.raises(SystemExit):
        asyncio.run(run_queued.main(jid))
    assert queue.load(tmp_path, jid)["status"] == "approved_waiting"  # still queued, nothing started


def _envelope():
    import json
    raw = (Path(__file__).parent / "fixtures" / "claude_raw_response.txt").read_text()
    return {"content": [{"type": "text", "text": raw}], "usage": {"input_tokens": 9000, "output_tokens": 700}, "stop_reason": "end_turn"}


def test_full_worker_path_stub_transport_no_api(monkeypatch, tmp_path):
    """Real worker -> claim -> gates -> planner parse -> render -> QC -> delivery, with the
    network replaced by a stored model response. No API call, no spend."""
    import json, shutil
    from datetime import datetime, timezone
    from app import run_queued, planner, pipeline, telegram
    from app.transcribe import Transcript, Segment
    dd = tmp_path; monkeypatch.setattr(settings, "data_dir", str(dd))
    monkeypatch.setattr(settings, "telegram_bot_token", "x", raising=False)
    monkeypatch.setattr(type(settings), "telegram_ready", property(lambda s: True), raising=False)
    now = datetime.now(timezone.utc).isoformat()
    for k, v in dict(anthropic_key="stub", claude_spend_approved=True, claude_credit_scope="promotional-only",
                     claude_promo_expires_at="2999-01-01T00:00:00+00:00", claude_balance_verified_at=now,
                     claude_daily_cap_usd=1.0, claude_total_cap_usd=2.0).items():
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setenv("CLAUDE_SPEND_APPROVED", "1")
    import json as _j
    _t = _j.loads((Path(__file__).parent / "fixtures" / "claude_transcript.json").read_text())
    tr = Transcript(language="he", segments=[Segment(start=x["start"], end=x["end"], text=x["text"]) for x in _t["segments"]])
    monkeypatch.setattr(pipeline, "transcribe", lambda *a, **k: tr)
    calls = []
    class R:
        def raise_for_status(self): pass
        def json(self): return _envelope()
    monkeypatch.setattr(planner.httpx, "post", lambda *a, **k: (calls.append(1), R())[1])
    sent = []
    async def st(self, chat_id, text): sent.append(("text", chat_id, text))
    async def sv(self, chat_id, path, caption="", as_document=False): sent.append(("video", chat_id, caption, Path(path).exists()))
    monkeypatch.setattr(telegram.TelegramClient, "send_text", st); monkeypatch.setattr(telegram.TelegramClient, "send_video", sv)
    (dd / "inbox").mkdir(); v = dd / "inbox" / "tg-9.mp4"; shutil.copy(Path(__file__).parent / "fixtures" / "claude_source.mp4", v)
    appr = {"yes_text": "כן", "yes_telegram_message_id": 77, "at": now, "proposal": {"instruction": "x"}}
    jid = queue.enqueue(dd, "42", "תעשה משהו קצבי", "claude", video=str(v), approval=appr)
    assert queue.load(dd, jid)["approval"]["yes_telegram_message_id"] == 77
    # delayed-verification notice: once only
    assert asyncio.run(run_queued.notify_delay(jid)) is True and asyncio.run(run_queued.notify_delay(jid)) is False
    assert sum(1 for s in sent if s[0] == "text") == 1 and queue.load(dd, jid)["status"] == "approved_waiting"
    # no claim -> refused, no API call
    try: asyncio.run(run_queued.main(jid))
    except SystemExit: pass
    assert calls == [] and queue.load(dd, jid)["status"] == "approved_waiting"
    claim.issue(dd, now, "stub console facts")
    asyncio.run(run_queued.main(jid))
    assert len(calls) == 1 and queue.load(dd, jid)["status"] == "finished"
    assert claim.peek(dd) is None                                # claim consumed
    vids = [s for s in sent if s[0] == "video"]
    assert len(vids) == 1 and vids[0][1] == "42" and vids[0][3]
    # idempotent: a finished job cannot rerun, no second call, no second delivery
    try: asyncio.run(run_queued.main(jid))
    except SystemExit: pass
    assert len(calls) == 1 and len([s for s in sent if s[0] == "video"]) == 1


def test_worker_refuses_without_recorded_owner_approval(monkeypatch, tmp_path):
    from datetime import datetime, timezone
    from app import run_queued
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    claim.issue(tmp_path, datetime.now(timezone.utc).isoformat(), "n")
    jid = queue.enqueue(tmp_path, "42", "x", "claude", video="/v.mp4")  # no approval record
    try: asyncio.run(run_queued.main(jid))
    except SystemExit: pass
    assert queue.load(tmp_path, jid)["status"] == "approved_waiting" and claim.peek(tmp_path) is not None
