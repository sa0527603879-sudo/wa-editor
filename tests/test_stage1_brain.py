"""Stage 1 (the brain): free-text understanding, plan approval, feedback -> standing rules. No network, no cost."""
import json, queue
import pytest
from editor.feedback import store as fb, rules


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(fb, "DIR", tmp_path)
    monkeypatch.setattr(fb, "SENT", tmp_path / "sent.jsonl")
    monkeypatch.setattr(fb, "EVENTS", tmp_path / "feedback.jsonl")
    return tmp_path


class FakeTG:
    def __init__(self): self.sent = []; self.calls = []
    def send(self, chat, text, reply_markup=None): self.sent.append((text, reply_markup))
    def call(self, method, **p): self.calls.append((method, p)); return True


def cb(data, chat=5):
    from editor.bot import test_bot as tb
    return {"callback_query": {"id": "c", "from": {"id": tb.OWNER}, "data": data, "message": {"message_id": 1, "chat": {"id": chat}}}}


def text_msg(t, chat=5):
    from editor.bot import test_bot as tb
    return {"message": {"from": {"id": tb.OWNER}, "chat": {"id": chat}, "text": t}}


def test_understand_falls_back_to_rules_without_key(monkeypatch):
    from editor.bot.understand import understand
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    u = understand("תוציא 2 רילים ויראליים")
    assert u["intent"] == "instruction" and u["n"] == 2 and u["style"] == "viral-bold" and u["brain"] == "rules"


def test_understand_uses_claude_and_clamps(monkeypatch):
    from editor.bot import understand as und
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    def fake_call(label, model, system, user, schema, cap, **kw):
        return schema(intent="instruction", n=9, style="cinematic", min_s=5, max_s=200, focus="רגעים מצחיקים",
                      avoid="הפתיחה", reply_he="הבנתי"), {"cost_usd": 0.0002}
    monkeypatch.setattr(und.client, "call", fake_call)
    u = und.understand("תעשה לי 9 קטעים קולנועיים מצחיקים בלי הפתיחה")
    assert u["n"] == 6 and u["min_s"] == 12 and u["max_s"] == 90 and u["style"] == "cinematic"
    assert u["focus"] == "רגעים מצחיקים" and u["avoid"] == "הפתיחה" and u["brain"] == "claude"
    line = und.request_for_prompt(dict(u, change="בלי הקטע השני"))
    assert "Wanted: רגעים מצחיקים" in line and "Avoid: הפתיחה" in line and "בלי הקטע השני" in line


def test_understand_error_falls_back(monkeypatch):
    from editor.bot import understand as und
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(und.client, "call", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    u = und.understand("3 רילים")
    assert u["brain"] == "rules" and u["n"] == 3 and "down" in u["error"]


def test_plan_ok_and_edit_flow():
    from editor.bot import test_bot as tb
    tg = FakeTG(); q = tb.APPROVALS.setdefault("job1", queue.Queue())
    assert tb.handle_feedback(tg, cb("p|job1|ok"), {})
    assert q.get_nowait() == ("ok", None)
    assert tb.handle_feedback(tg, cb("p|job1|edit"), {})
    assert tb.PLAN_EDIT == {5: "job1"} and "מה לשנות" in tg.sent[-1][0]
    assert tb.handle_feedback(tg, text_msg("בלי הקטע השני"), {})
    assert q.get_nowait() == ("edit", "בלי הקטע השני") and tb.PLAN_EDIT == {}
    tb.APPROVALS.pop("job1")


def test_stale_plan_button():
    from editor.bot import test_bot as tb
    tg = FakeTG()
    assert tb.handle_feedback(tg, cb("p|gone|ok"), {})
    assert tg.calls[-1][1]["text"] == "התוכנית הזאת כבר לא פעילה"


def test_ask_plan_times_out(monkeypatch):
    from editor.bot import test_bot as tb
    monkeypatch.setattr(tb, "PLAN_TIMEOUT_S", 0.05)
    tg = FakeTG()
    assert tb.ask_plan(tg, 5, "job2", "תוכנית") == ("timeout", None)
    assert "job2" not in tb.APPROVALS
    assert json.loads(json.dumps(tg.sent[0][1]))["inline_keyboard"][0][0]["callback_data"] == "p|job2|ok"


def test_rules_distill_delete_and_prompt(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    fb.register_sent("j/reel1", 1, style="viral-bold", hook="h", s=0, e=30)
    fb.add_rating("j/reel1", 2); fb.add_comment("j/reel1", "הכתוביות קטנות מדי")
    seen = {}
    def fake_call(label, model, system, user, schema, cap, **kw):
        seen["user"] = user
        return schema(rules=[dict(area="captions", rule_he="כתוביות גדולות יותר", rule_en="Make captions larger", evidence=1),
                             dict(area="style", rule_he="פחות ויראלי", rule_en="Avoid viral-bold", evidence=1)]), {"cost_usd": 0.004}
    monkeypatch.setattr(rules.client, "call", fake_call)
    d = rules.distill()
    assert len(d["rules"]) == 2 and "הכתוביות קטנות מדי" in seen["user"]
    assert "Make captions larger" in rules.as_prompt() and "1. כתוביות גדולות יותר" in rules.summary_he()
    assert rules.delete(2) == "פחות ויראלי" and rules.delete(9) is None
    rules.distill()
    assert "Avoid viral-bold" in seen["user"]          # deleted rules are passed back so they are not re-learned


def test_rule_delete_button():
    from editor.bot import test_bot as tb
    rules.save(dict(rules=[dict(area="hooks", rule_he="פתיח קצר", rule_en="Short hooks", evidence=1)], deleted=[]))
    tg = FakeTG()
    assert tb.handle_feedback(tg, cb("x|1"), {})
    assert rules.load()["rules"] == [] and "מחקתי" in tg.sent[-1][0]


def test_ledger_releases_stale_reservations():
    import time
    from editor.llm import client
    d = {"spent_usd": 0.01, "reserved_usd": 0.06, "calls": 2}            # old-format ledger with a leaked reservation
    client._expire(d); assert d["reserved_usd"] == 0
    d["open"] = {"dead": [1.0, time.time() - 3600], "live": [0.5, time.time()]}
    client._expire(d); assert d["reserved_usd"] == 0.5 and list(d["open"]) == ["live"]


def test_rules_empty_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    fb.add_comment("k", "משהו")
    assert rules.distill()["rules"] == [] and rules.as_prompt() == ""
