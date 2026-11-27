from pathlib import Path
import pytest
from app.security import check_media_url, Idempotency, SpendCap, JobJournal

def test_ssrf_blocks_foreign_host():
    check_media_url("https://api.telegram.org/file/bot123/x/file.mp4")
    check_media_url("http://127.0.0.1:8081/file/bot123/x/file.mp4")
    with pytest.raises(ValueError):
        check_media_url("https://evil.example.com/steal")
    with pytest.raises(ValueError):
        check_media_url("http://api.telegram.org/no-tls")

def test_idempotency(tmp_path):
    i1 = Idempotency(tmp_path)
    assert i1.is_new("m1") and not Idempotency(tmp_path).is_new("m1")

def test_spend_cap_blocks(tmp_path):
    s = SpendCap(tmp_path, max_calls_per_day=2)
    assert s.consume() == 1 and s.consume() == 2
    with pytest.raises(RuntimeError):
        s.consume()

def test_job_journal_marks_interrupted(tmp_path):
    j = JobJournal(tmp_path)
    j.write("a", "running"); j.write("b", "done")
    intr = j.interrupted()
    assert [x["id"] for x in intr] == ["a"]
    import json
    assert json.loads((tmp_path / "jobs" / "a.json").read_text())["status"] == "interrupted"
