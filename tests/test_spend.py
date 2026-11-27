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
