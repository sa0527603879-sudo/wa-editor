"""Mocked validation of the Gemini planner integration. NO live calls: httpx is
monkeypatched. Proves request shape, JSON parsing, EDL validation and the
fail-closed gate while the billing tier is unverified."""
import json, os
from pathlib import Path
from app.planner import plan
from app.transcribe import Transcript, Segment as TSeg
from app.library import Library

LIB = Library(Path(__file__).parent.parent / "library")
TR = Transcript(language="he", segments=[TSeg(start=0.0, end=2.0, text="שלום")])
EDL_JSON = {"project_id": "g1", "segments": [{"source_start": 0, "source_end": 5}],
            "captions": [{"start": 0, "end": 2, "text": "שלום"}], "overlays": [],
            "audio": {"music_id": None, "sfx": []}}

class _Resp:
    def raise_for_status(self): pass
    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(EDL_JSON)}]}}],
                "usageMetadata": {"promptTokenCount": 1234, "candidatesTokenCount": 56}}

def test_gemini_planner_fail_closed(monkeypatch):
    monkeypatch.delenv("GEMINI_VERIFIED_FREE", raising=False)
    try:
        plan("g1", 10.0, TR, "תערוך", LIB, gemini_key="k")
        assert False, "must be fail-closed"
    except RuntimeError as e:
        assert "fail-closed" in str(e)

def test_gemini_planner_request_and_parse(monkeypatch):
    monkeypatch.setenv("GEMINI_VERIFIED_FREE", "1")
    calls = {}
    def fake_post(url, json=None, timeout=None, headers=None):
        calls["url"] = url; calls["json"] = json
        return _Resp()
    monkeypatch.setattr("app.planner.httpx.post", fake_post)
    edl, usage = plan("g1", 10.0, TR, "תערוך", LIB, gemini_key="k", gemini_model="gemini-3.8-flash")
    assert "gemini-3.8-flash:generateContent" in calls["url"]
    assert "system_instruction" in calls["json"]
    payload = json.loads(calls["json"]["contents"][0]["parts"][0]["text"])
    assert payload["instruction_from_user"] == "תערוך"
    assert payload["library_manifest"] is not None
    assert edl.segments[0].source_end == 5.0
    assert usage == {"input_tokens": 1234, "output_tokens": 56}

def test_offline_still_default_without_keys(monkeypatch):
    monkeypatch.delenv("GEMINI_VERIFIED_FREE", raising=False)
    edl, usage = plan("g2", 10.0, TR, "תחתוך ל-5 השניות הראשונות", LIB)
    assert usage is None
    # trim word -> dead-air speech cut within the 5s bound (established behavior)
    assert max(s.source_end for s in edl.segments) <= 5.0
    assert edl.segments[0].source_start == 0.0
