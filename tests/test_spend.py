from pathlib import Path
import pytest
from app.spend import DollarSpendCap

def test_dollar_cap_blocks(tmp_path):
    cap = DollarSpendCap(tmp_path, daily_cap_usd=0.50, total_cap_usd=1.0)
    cap.gate("claude-sonnet-5-5", est_input=10_000, est_output=1_000)  # $0.03 est
    cap.record("claude-sonnet-5-5", 100_000, 5_000)  # $0.25 spent
    with pytest.raises(RuntimeError):
        cap.gate("claude-sonnet-5-5", est_input=150_000, est_output=5_000)  # $0.35 est; 0.25+0.35 > 0.50 daily

def test_total_cap_blocks(tmp_path):
    cap = DollarSpendCap(tmp_path, daily_cap_usd=100, total_cap_usd=0.10)
    with pytest.raises(RuntimeError):
        cap.gate("claude-opus-5-5", est_input=50_000, est_output=5_000)  # ~$0.30 > $0.10 total

def test_unknown_model_conservative_rate(tmp_path):
    cap = DollarSpendCap(tmp_path, daily_cap_usd=10, total_cap_usd=100)
    est = cap.gate("future-model-9", est_input=1_000_000, est_output=0)
    assert est == pytest.approx(5.0)  # unknown model priced high, not zero


def test_env_configured_caps(monkeypatch, tmp_path):
    """CLAUDE_DAILY_CAP_USD / CLAUDE_TOTAL_CAP_USD flow from env into Settings,
    so activation can bind the approved promotional-only amount exactly."""
    monkeypatch.setenv("CLAUDE_DAILY_CAP_USD", "1.5")
    monkeypatch.setenv("CLAUDE_TOTAL_CAP_USD", "42.0")
    monkeypatch.setenv("CLAUDE_CREDIT_SCOPE", "promotional-only")
    from app.config import Settings
    s = Settings()
    assert s.claude_daily_cap_usd == 1.5
    assert s.claude_total_cap_usd == 42.0
    assert s.claude_credit_scope == "promotional-only"


def test_total_cap_blocks_before_promo_exhaustion(tmp_path):
    """A total cap set below the observed promo balance raises pre-call once
    nominal usage approaches it - the app stops before the credit runs out."""
    cap = DollarSpendCap(tmp_path, daily_cap_usd=1000, total_cap_usd=0.20)
    cap.record("claude-haiku-5-5", 100_000, 10_000)  # $0.015 nominal
    cap.gate("claude-haiku-5-5", est_input=100_000, est_output=10_000)  # still under
    import pytest
    with pytest.raises(RuntimeError):
        cap.gate("claude-sonnet-5-5", est_input=200_000, est_output=10_000)  # would exceed


def _pg(tmp_path, **kw):
    from app.spend import PromotionalGate
    from datetime import datetime, timedelta, timezone
    fresh = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    future = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    args = dict(daily_cap_usd=5.0, total_cap_usd=10.0,
                promo_expires_at=future, credit_scope="promotional-only",
                balance_verified_at=fresh)
    args.update(kw)
    return PromotionalGate(tmp_path, **args)


def test_promo_gate_happy_path_reserve_settle(tmp_path):
    pg = _pg(tmp_path)
    rid = pg.reserve("claude-haiku-5-5", 60_000, 4096)
    cost = pg.settle(rid, "claude-haiku-5-5", 50_000, 2000)
    assert cost > 0


def test_promo_gate_expiry_wallclock(tmp_path):
    import pytest
    past = "2020-01-01T00:00:00+00:00"
    pg = _pg(tmp_path, promo_expires_at=past)
    with pytest.raises(RuntimeError, match="hard-stop"):
        pg.reserve("claude-haiku-5-5", 1000, 100)


def test_promo_gate_requires_expiry_in_promo_scope(tmp_path):
    import pytest
    pg = _pg(tmp_path, promo_expires_at="")
    with pytest.raises(RuntimeError, match="EXPIRES"):
        pg.reserve("claude-haiku-5-5", 1000, 100)


def test_promo_gate_stale_balance_fails_closed(tmp_path):
    import pytest
    from datetime import datetime, timedelta, timezone
    old = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    pg = _pg(tmp_path, balance_verified_at=old)
    with pytest.raises(RuntimeError, match="stale"):
        pg.reserve("claude-haiku-5-5", 1000, 100)
    pg2 = _pg(tmp_path, balance_verified_at="")
    with pytest.raises(RuntimeError, match="balance"):
        pg2.reserve("claude-haiku-5-5", 1000, 100)


def test_promo_gate_concurrent_reservations_block(tmp_path):
    """Outstanding worst-case reservations count toward the cap: two concurrent
    $0.161 reservations against a $0.30 cap make the second one raise pre-call."""
    import pytest
    pg = _pg(tmp_path, total_cap_usd=0.30)
    pg.reserve("claude-sonnet-5-5", 60_000, 4096)   # worst $0.161 reserved
    with pytest.raises(RuntimeError, match="total cap incl. reservations"):
        pg.reserve("claude-sonnet-5-5", 60_000, 4096)  # 0.322 > 0.30 -> blocked


def test_promo_gate_failed_call_keeps_worst_case(tmp_path):
    import json
    pg = _pg(tmp_path)
    rid = pg.reserve("claude-sonnet-5-5", 60_000, 4096)
    pg.fail(rid)
    d = json.loads(pg.cap.path.read_text())
    assert d["total_usd"] > 0 and d["failed_worst_usd"] > 0
    assert d["reservations"] == {}
