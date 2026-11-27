import json, time
from pathlib import Path
import pytest
from app import claim
from app.config import settings
from app.pipeline import run_edit, run_edit_revision
from app.transcribe import Transcript, Segment
from app.edl import EditDecisionList

SAMPLE = Path(__file__).parent / "sample.mp4"

def test_claim_one_shot_expiry_scope(tmp_path):
    claim.issue(tmp_path, "2026-11-27T14:00:00+02:00", now=1000)
    assert claim.take(tmp_path, now=1001)["runs"] == 1
    with pytest.raises(RuntimeError):
        claim.take(tmp_path, now=1002)  # consumed
    claim.issue(tmp_path, "x", now=1000)
    with pytest.raises(RuntimeError):
        claim.take(tmp_path, now=1000 + 99999)  # expired
    claim.issue(tmp_path, "x", scope="paid", now=1000)
    with pytest.raises(RuntimeError):
        claim.take(tmp_path, now=1001)  # wrong scope

TR = Transcript(language="he", segments=[Segment(start=0.2, end=2.4, text="משפט ראשון לבדיקה."),
                                         Segment(start=2.6, end=5.0, text="משפט שני לבדיקה.")])

@pytest.mark.skipif(not SAMPLE.exists(), reason="no sample")
def test_claude_run_needs_claim_and_consumes_it(monkeypatch, tmp_path):
    import app.pipeline as pl
    monkeypatch.setattr(settings, "anthropic_key", "k")
    monkeypatch.setattr(settings, "claude_spend_approved", True)
    monkeypatch.setattr(settings, "claude_credit_scope", "promotional-only")
    monkeypatch.setattr(settings, "claude_promo_expires_at", "2999-01-01T00:00:00+00:00")
    from datetime import datetime, timezone
    monkeypatch.setattr(settings, "claude_balance_verified_at", datetime.now(timezone.utc).isoformat())
    calls = []
    def fake_plan(pid, dur, tr, ins, lib, **kw):
        calls.append(ins)
        if kw.get("api_key"):
            edl = EditDecisionList(project_id=pid, segments=[{"source_start": 0, "source_end": 5}],
                                   captions=[{"start": 0.2, "end": 2.4, "text": "משפט ראשון לבדיקה."}])
            return edl, {"input_tokens": 1000, "output_tokens": 200}
        return real_plan(pid, dur, tr, ins, lib, **kw)
    real_plan = pl.plan
    monkeypatch.setattr(pl, "plan", fake_plan)
    # no claim: refuses BEFORE any provider call
    with pytest.raises(RuntimeError):
        run_edit(SAMPLE, "משהו מרגש", tmp_path, transcript_override=TR, provider="claude")
    assert not any(c == "משהו מרגש" for c in calls)
    claim.issue(tmp_path, "2026-11-27T14:00:00+02:00")
    r = run_edit(SAMPLE, "משהו מרגש", tmp_path, transcript_override=TR, provider="claude")
    assert r["planner_source"].startswith("claude:") and r["spend"]["nominal_usd"] > 0
    assert claim.peek(tmp_path) is None  # consumed: Claude is off again
    # offline provider never touches Claude even with key+flag set
    r2 = run_edit(SAMPLE, "ערוך עם כתוביות", tmp_path, transcript_override=TR)
    assert r2["planner_source"] == "offline"
    # revision chain: instruction history kept, original artifacts kept, new output-rN
    proj = Path(r["project"])
    rev = run_edit_revision(proj, "תוסיף זום", tmp_path)
    assert (proj / "output.mp4").exists() and (proj / f"output-r{rev['revision']}.mp4").exists()
    hist = json.loads((proj / "instructions.json").read_text())
    assert [h["provider"] for h in hist] == ["claude", "offline"]
    from app.pipeline import cumulative_instruction
    assert "משהו מרגש" in cumulative_instruction(proj, "תקטין")
