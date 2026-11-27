import pytest
from app.spend import PaidGeminiGate


def test_no_cap_fails_closed(tmp_path):
    with pytest.raises(RuntimeError, match="budget not set"):
        PaidGeminiGate(tmp_path, 0.0).reserve("gemini-3.5-flash", 60000, 4096)


def test_unknown_model_fails_closed(tmp_path):
    with pytest.raises(RuntimeError, match="no official price"):
        PaidGeminiGate(tmp_path, 1.0).reserve("gemini-9-mystery", 1000, 100)


def test_one_dollar_cap_precall_stop(tmp_path):
    g = PaidGeminiGate(tmp_path, 1.0)
    # worst case per call: 60k*1.5/1e6 + 4096*9/1e6 = 0.127 USD
    rids = [g.reserve("gemini-3.5-flash", 60000, 4096) for _ in range(7)]
    with pytest.raises(RuntimeError, match="cap incl. reservations"):
        g.reserve("gemini-3.5-flash", 60000, 4096)  # 8th would exceed $1 incl. reservations
    spent = g.settle(rids[0], "gemini-3.5-flash", 10000, 1000)
    assert 0 < spent < 0.05


def test_failed_call_keeps_worst_case(tmp_path):
    g = PaidGeminiGate(tmp_path, 1.0)
    r = g.reserve("gemini-3.5-flash", 60000, 4096)
    g.fail(r)
    import json
    d = json.loads((tmp_path / "spend-gemini.json").read_text())
    assert d["total_usd"] > 0.12 and not d["reservations"]
