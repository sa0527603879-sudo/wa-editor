"""Gemini TTS narration with a hard dollar cap. Approved by the user 2026-11-28 21:43 ("אני מאשר"): narration only,
$2 TOTAL cumulative, separate from the earlier $5 caption approval. Fail closed: needs GEMINI_API_KEY (process env only,
never on disk), GEMINI_TTS_APPROVED=1 and GEMINI_TTS_TOTAL_CAP_USD > 0. Every call reserves its worst-case cost BEFORE the
request (under a file lock); a call whose outcome is unknown keeps the worst case as spent. Each call is logged with the
running total. Stdlib only (runs in the render venv). Official prices: ai.google.dev/gemini-api/docs/pricing (25 audio
tokens/s; 3.8 Flash TTS $9/M audio out through 2026-12-31 then $18/M; Flash-Lite $6/M then $12/M; text in $0.50/M then $1/M)."""
import base64, fcntl, json, os, time, urllib.request, urllib.error, wave
from pathlib import Path

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
PRICES = {  # model -> ((in, out) USD per 1M tokens through 2026-12-31, (in, out) from 2027-01-01)
    "gemini-3.8-flash-tts": ((0.50, 9.0), (1.0, 18.0)),
    "gemini-3.8-flash-lite-tts": ((0.50, 6.0), (1.0, 12.0)),
}
TOK_PER_S = 25

def _price(model, now=None):
    a, b = PRICES[model]  # unknown model -> KeyError -> fail closed
    return b if (now or time.time()) >= 1798761600 else a  # 2027-01-01 00:00 UTC

def _paths():
    d = Path(os.environ.get("GEMINI_TTS_DIR", os.environ.get("DATA_DIR", "/var/lib/wa-editor"))) / "anim"
    d.mkdir(parents=True, exist_ok=True)
    return d / "gemini-tts-spend.json", d / "gemini-tts-calls.jsonl", d / "gemini-tts.lock"

def worst_case(model, text):
    pi, po = _price(model)
    in_tok = len(text) // 2 + 80  # generous for Hebrew
    secs = max(6.0, len(text.split()) / 1.6 * 1.6 + 4)  # slow speech x1.6 margin
    out_tok = int(secs * TOK_PER_S)
    return (in_tok * pi + out_tok * po) / 1e6

def _guard():
    if os.environ.get("GEMINI_TTS_APPROVED") != "1": raise RuntimeError("gemini tts off: GEMINI_TTS_APPROVED != 1")
    cap = float(os.environ.get("GEMINI_TTS_TOTAL_CAP_USD", "0") or 0)
    if cap <= 0: raise RuntimeError("gemini tts off: no cap")
    if not os.environ.get("GEMINI_API_KEY"): raise RuntimeError("gemini tts off: no key in env")
    return cap

def _reserve(model, text, cap):
    sp, log, lock = _paths(); est = worst_case(model, text)
    with open(lock, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        d = json.loads(sp.read_text()) if sp.exists() else {"total_usd": 0.0, "calls": 0}
        if d["total_usd"] + est > cap:
            raise RuntimeError(f"gemini tts cap: ${d['total_usd']:.4f} + worst-case ${est:.4f} > ${cap:.2f}")
        d["total_usd"] = round(d["total_usd"] + est, 6); d["calls"] += 1; sp.write_text(json.dumps(d))
    return est

def _settle(est, actual, entry):
    sp, log, lock = _paths()
    with open(lock, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        d = json.loads(sp.read_text()); d["total_usd"] = round(d["total_usd"] - est + actual, 6); sp.write_text(json.dumps(d))
        entry.update(cost_usd=round(actual, 6), total_usd=d["total_usd"], ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        with open(log, "a") as f: f.write(json.dumps(entry, ensure_ascii=False) + "\n")

MALE, FEMALE = "Charon", "Kore"  # prebuilt Gemini voices (male / female)

def synth(model, voice, text, out_wav, timeout=90, duet=None):
    """duet: {"Man": voiceName, "Woman": voiceName}; text must then be lines 'Man: ...' / 'Woman: ...' (one call, two voices)."""
    cap = _guard(); est = _reserve(model, text, cap)
    entry = {"model": model, "voice": voice if not duet else "duet:" + "+".join(duet.values()), "chars": len(text)}
    if duet:
        sc = {"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": [
            {"speaker": k, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v}}} for k, v in duet.items()]}}
    else:
        sc = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}
    parts = [{"text": text}]
    if duet:  # one text part per turn, each tagged with its speaker
        parts = []
        for ln in text.split("\n"):
            k, _, t = ln.partition(": ")
            parts.append({"text": t, "speechMetadata": {"speaker": k}})
    body = {"contents": [{"parts": parts}], "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": sc}}
    req = urllib.request.Request(URL.format(model=model), data=json.dumps(body).encode(),
                                 headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: resp = json.load(r)
        u = resp.get("usageMetadata", {}); pi, po = _price(model)
        part = resp["candidates"][0]["content"]["parts"][0]["inlineData"]
        pcm = base64.b64decode(part["data"])
        out_tok = int(u.get("candidatesTokenCount") or len(pcm) / 48000 * TOK_PER_S)
        actual = (int(u.get("promptTokenCount", 0)) * pi + out_tok * po) / 1e6
        entry.update(in_tokens=u.get("promptTokenCount"), out_tokens=out_tok, bytes=len(pcm))
    except urllib.error.HTTPError as e:
        # 4xx before generation normally bills nothing, but billing is unknown: keep the worst case counted
        det = ""
        try: det = e.read().decode()[:300]
        except Exception: pass
        _settle(est, est, {**entry, "error": f"http {e.code} {det}"}); raise RuntimeError(f"gemini http {e.code} {det}")
    except Exception as e:
        _settle(est, est, {**entry, "error": str(e)[:100]}); raise RuntimeError("gemini tts failed: " + str(e)[:100])
    _settle(est, actual, entry)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
    return f"gemini {model} {entry['voice']}"
