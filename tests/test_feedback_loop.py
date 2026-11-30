"""Learning loop: owner ratings + comments are stored, survive restarts, and flow back into the next job."""
import json
import pytest
from editor.feedback import store as fb


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(fb, "DIR", tmp_path)
    monkeypatch.setattr(fb, "SENT", tmp_path / "sent.jsonl")
    monkeypatch.setattr(fb, "EVENTS", tmp_path / "feedback.jsonl")
    return tmp_path


def test_empty_store_changes_nothing():
    assert fb.as_prompt() == ""
    assert fb.best_style() is None
    assert "עוד אין משוב" in fb.summary()


def test_rating_and_comment_reach_the_prompt():
    fb.register_sent("job1/reel1", 501, style="viral-bold", hook="הסוד של הצוללות", first="ב-1917 הכול השתנה", s=10.0, e=42.0)
    fb.add_rating("job1/reel1", 2)
    fb.add_comment("job1/reel1", "הכתוביות קטנות מדי והפתיחה איטית")
    p = fb.as_prompt()
    assert "rating 2/5" in p and "viral-bold" in p and "הכתוביות קטנות מדי" in p and "32s long" in p
    assert fb.key_for_message(501) == "job1/reel1"


def test_latest_rating_wins_and_comments_accumulate():
    fb.register_sent("j/reel1", 1, style="cinematic")
    fb.add_rating("j/reel1", 2); fb.add_rating("j/reel1", 5)
    fb.add_comment("j/reel1", "א"); fb.add_comment("j/reel1", "ב")
    (r,) = fb.reels()
    assert r["rating"] == 5 and r["comments"] == ["א", "ב"]


def test_best_style_needs_votes_and_a_good_mean():
    for i, (style, n) in enumerate([("cinematic", 5), ("cinematic", 4), ("viral-bold", 5), ("luxury-minimal", 2), ("luxury-minimal", 1)]):
        fb.register_sent(f"j/reel{i}", i, style=style); fb.add_rating(f"j/reel{i}", n)
    assert fb.best_style() == "cinematic"           # viral-bold has only one vote; luxury is rated low
    assert fb.best_style(["luxury-minimal"]) is None


def test_bad_rating_rejected_and_broken_line_ignored(tmp_store):
    with pytest.raises(ValueError):
        fb.add_rating("k", 9)
    fb.add_rating("k", 3)
    with open(tmp_store / "feedback.jsonl", "a", encoding="utf-8") as f:
        f.write('{"key": "k", "rat')  # crash mid-write
    assert fb.reels()[0]["rating"] == 3


class FakeTG:
    def __init__(self): self.sent = []; self.calls = []
    def send(self, chat, text, reply_markup=None): self.sent.append(text)
    def call(self, method, **p): self.calls.append((method, p)); return True


def test_bot_rating_tap_then_comment(monkeypatch):
    from editor.bot import test_bot as tb
    tg, awaiting = FakeTG(), {}
    fb.register_sent("20261130-1/reel1", 77, style="cinematic")
    tap = {"callback_query": {"id": "c1", "from": {"id": tb.OWNER}, "data": "r|20261130-1/reel1|4",
                              "message": {"message_id": 77, "chat": {"id": 5}}}}
    assert tb.handle_feedback(tg, tap, awaiting)
    assert awaiting == {5: "20261130-1/reel1"} and any(m == "answerCallbackQuery" for m, _ in tg.calls)
    edit = next(p for m, p in tg.calls if m == "editMessageReplyMarkup")
    assert json.loads(edit["reply_markup"])["inline_keyboard"][0][3]["text"] == "✓4"
    note = {"message": {"from": {"id": tb.OWNER}, "chat": {"id": 5}, "text": "יותר זום על הפנים"}}
    assert tb.handle_feedback(tg, note, awaiting)
    (r,) = fb.reels()
    assert r["rating"] == 4 and r["comments"] == ["יותר זום על הפנים"] and awaiting == {}


def test_bot_text_reply_to_reel_with_leading_rating():
    from editor.bot import test_bot as tb
    fb.register_sent("j/reel2", 88, style="viral-bold")
    msg = {"message": {"from": {"id": tb.OWNER}, "chat": {"id": 5}, "text": "3/5 הקצב טוב אבל הסוף נחתך",
                       "reply_to_message": {"message_id": 88}}}
    assert tb.handle_feedback(FakeTG(), msg, {})
    (r,) = fb.reels()
    assert r["rating"] == 3 and r["comments"] == ["הקצב טוב אבל הסוף נחתך"]


def test_bot_ignores_strangers_and_plain_instructions():
    from editor.bot import test_bot as tb
    stranger = {"callback_query": {"id": "c", "from": {"id": 1}, "data": "r|x/reel1|5", "message": {"message_id": 1, "chat": {"id": 1}}}}
    assert tb.handle_feedback(FakeTG(), stranger, {}) and fb.reels() == []
    instruction = {"message": {"from": {"id": tb.OWNER}, "chat": {"id": 5}, "text": "תוציא 3 רילסים ויראליים"}}
    assert not tb.handle_feedback(FakeTG(), instruction, {})   # no pending comment -> goes to the job flow


def test_moments_prompt_includes_feedback(monkeypatch):
    from editor.podcast import moments_llm
    seen = {}
    class P:
        summary = "s"; moments = []
    def fake_call(label, model, system, user, schema, cap, **kw):
        seen["system"] = system; return P(), {}
    monkeypatch.setattr(moments_llm.client, "call", fake_call)
    monkeypatch.setattr(moments_llm, "sentences", lambda idx: [dict(s=0, e=5, text="שלום", i0=0, i1=1)])
    moments_llm.mine({"probe": {"duration": 60}}, "he", "claude-sonnet-5-5", 1.0, feedback="OWNER FEEDBACK X", request="רק קטעים מצחיקים")
    assert "OWNER FEEDBACK X" in seen["system"] and "רק קטעים מצחיקים" in seen["system"]
    moments_llm.mine({"probe": {"duration": 60}}, "he", "claude-sonnet-5-5", 1.0)
    assert "OWNER" not in seen["system"]   # no feedback -> original prompt, bake-off comparable


def test_ledger_lock_works_on_this_os(tmp_path, monkeypatch):
    from editor.llm import client
    monkeypatch.setattr(client, "LEDGER", tmp_path / "ledger-test.json")
    assert client._locked(lambda d: d.update(spent_usd=1.5) or d["spent_usd"]) == 1.5
    assert json.loads((tmp_path / "ledger-test.json").read_text())["spent_usd"] == 1.5
