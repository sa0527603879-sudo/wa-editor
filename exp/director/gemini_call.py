"""Gemini video understanding / critic call (gemini-3.8-flash), capped by gate.py. Needs GEMINI_API_KEY in env and GEMINI_EXP_CAP_USD."""
import base64, json, os, sys, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(__file__)); import gate
MODEL = "gemini-3.8-flash"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
def call(label, video_path, prompt, max_out=6000, fps=None, timeout=180):
    cap = float(os.environ.get("GEMINI_EXP_CAP_USD", "0") or 0)
    if cap <= 0 or not os.environ.get("GEMINI_API_KEY"): raise RuntimeError("gemini exp off: no cap or key")
    raw = open(video_path, "rb").read()
    if len(raw) > 18_000_000: raise RuntimeError("video too large for inline")
    dur = float(os.popen(f"ffprobe -v error -show_entries format=duration -of csv=p=0 {video_path}").read() or 20)
    est_in = int(dur * 330) + len(prompt) // 2 + 500
    est = gate.reserve("gemini", MODEL, est_in, max_out, cap)
    vp = {"inlineData": {"mimeType": "video/mp4", "data": base64.b64encode(raw).decode()}}
    if fps: vp["videoMetadata"] = {"fps": fps}
    body = {"contents": [{"parts": [vp, {"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": max_out, "temperature": 0.3}}
    req = urllib.request.Request(URL.format(m=MODEL), data=json.dumps(body).encode(), headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "content-type": "application/json"})
    entry = {"label": label, "model": MODEL, "video_bytes": len(raw)}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: resp = json.load(r)
        u = resp.get("usageMetadata", {}); tin = int(u.get("promptTokenCount", 0)); tout = int(u.get("candidatesTokenCount", 0)) + int(u.get("thoughtsTokenCount", 0))
        actual = gate.cost(MODEL, tin, tout); entry.update(in_tokens=tin, out_tokens=tout)
        text = "".join(p.get("text", "") for p in resp["candidates"][0]["content"]["parts"])
    except urllib.error.HTTPError as e:
        det = ""
        try: det = e.read().decode()[:300]
        except Exception: pass
        gate.settle("gemini", est, est, {**entry, "error": f"http {e.code} {det}"}); raise RuntimeError(f"gemini http {e.code} {det}")
    except Exception as e:
        gate.settle("gemini", est, est, {**entry, "error": str(e)[:100]}); raise RuntimeError("gemini failed: " + str(e)[:100])
    total = gate.settle("gemini", est, actual, entry)
    return text, {"in": tin, "out": tout, "cost_usd": round(actual, 6), "total_usd": total}
