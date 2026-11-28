import base64, io, json, wave, pytest
from app.captions_anim import gemini_tts as G, tts

TEXT = "שלום לכולם, זה סיפור קצר על שועל קטן."

class Resp:
    def __init__(self, d): self.b = json.dumps(d).encode()
    def read(self, *a): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): pass

def _env(monkeypatch, tmp_path, cap="2", approved="1", key="SECRETKEY123"):
    monkeypatch.setenv("GEMINI_TTS_DIR", str(tmp_path)); monkeypatch.setenv("GEMINI_TTS_TOTAL_CAP_USD", cap)
    monkeypatch.setenv("GEMINI_TTS_APPROVED", approved)
    if key: monkeypatch.setenv("GEMINI_API_KEY", key)
    else: monkeypatch.delenv("GEMINI_API_KEY", raising=False)

def _ok(monkeypatch, secs=3, seen=None):
    pcm = b"\x00\x01" * int(24000 * secs)
    def fake(req, timeout=0):
        if seen is not None: seen.append(req)
        return Resp({"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(pcm).decode()}}]}}],
                     "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": secs * 25}})
    monkeypatch.setattr(G.urllib.request, "urlopen", fake)

@pytest.mark.parametrize("kw", [dict(approved="0"), dict(cap="0"), dict(key=None)])
def test_fail_closed(monkeypatch, tmp_path, kw):
    _env(monkeypatch, tmp_path, **kw); _ok(monkeypatch)
    with pytest.raises(RuntimeError): G.synth("gemini-3.8-flash-tts", "Kore", TEXT, str(tmp_path / "o.wav"))
    assert not (tmp_path / "anim" / "gemini-tts-calls.jsonl").exists()

def test_call_logs_and_totals_actual_cost(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path); seen = []; _ok(monkeypatch, 3, seen)
    out = tmp_path / "o.wav"; label = G.synth("gemini-3.8-flash-tts", "Kore", TEXT, str(out))
    assert label.startswith("gemini") and wave.open(str(out)).getframerate() == 24000
    assert seen[0].headers["X-goog-api-key"] == "SECRETKEY123" and "SECRETKEY123" not in seen[0].full_url
    e = json.loads((tmp_path / "anim" / "gemini-tts-calls.jsonl").read_text().splitlines()[-1])
    assert e["out_tokens"] == 75 and abs(e["cost_usd"] - (20 * 0.5 + 75 * 9.0) / 1e6) < 1e-9 and e["total_usd"] == e["cost_usd"]
    assert "SECRETKEY123" not in json.dumps(e)

def test_cap_blocks_before_request(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path, cap="0.0001"); _ok(monkeypatch, 3, seen := [])
    with pytest.raises(RuntimeError, match="cap"): G.synth("gemini-3.8-flash-tts", "Kore", TEXT, str(tmp_path / "o.wav"))
    assert seen == []

def test_failed_call_keeps_worst_case(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    def boom(req, timeout=0): raise OSError("net")
    monkeypatch.setattr(G.urllib.request, "urlopen", boom)
    with pytest.raises(RuntimeError): G.synth("gemini-3.8-flash-tts", "Kore", TEXT, str(tmp_path / "o.wav"))
    d = json.loads((tmp_path / "anim" / "gemini-tts-spend.json").read_text())
    assert abs(d["total_usd"] - G.worst_case("gemini-3.8-flash-tts", TEXT)) < 1e-9

def test_unknown_model_fails_closed(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    with pytest.raises(KeyError): G.synth("gemini-9-tts", "Kore", TEXT, str(tmp_path / "o.wav"))

def test_engine_order(monkeypatch):
    monkeypatch.delenv("ANIM_TTS_ORDER", raising=False)
    for k in ("GEMINI_TTS_APPROVED", "GEMINI_API_KEY", "GEMINI_TTS_TOTAL_CAP_USD"): monkeypatch.delenv(k, raising=False)
    assert tts.engines()[0].startswith("edge")
    monkeypatch.setenv("GEMINI_TTS_APPROVED", "1"); monkeypatch.setenv("GEMINI_API_KEY", "k"); monkeypatch.setenv("GEMINI_TTS_TOTAL_CAP_USD", "2")
    assert tts.engines()[0].startswith("gemini:") and tts.engines()[-1] == "piper"


def test_duet_parse_clean_and_request(monkeypatch):
    from app.captions_anim import tts, planner
    s = "גבר: מה שלומך?\nאישה: מצוין, תודה."
    assert tts.is_duet(s) and tts.clean(s) == "מה שלומך? מצוין, תודה." and not tts.is_duet("סתם טקסט")
    assert tts.is_duet(planner.write_dialogue_offline("חתולה בים"))
    monkeypatch.setenv("ANIM_VOICE_GENDER", "male"); monkeypatch.setenv("GEMINI_TTS_APPROVED", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "x"); monkeypatch.setenv("GEMINI_TTS_TOTAL_CAP_USD", "2"); monkeypatch.delenv("ANIM_TTS_ORDER", raising=False)
    assert tts.engines()[0].endswith("Charon")
    monkeypatch.setenv("ANIM_VOICE_GENDER", "female"); assert tts.engines()[0].endswith("Kore")
