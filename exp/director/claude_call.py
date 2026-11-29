"""Claude call for the experiment. Fail closed: CLAUDE_EXP_CAP_USD>0, key in env, a per-call claim (app.claim.take, issued by the
supervisor after a fresh console check showing promo-only credit) and the dollar gate. Executor credit only; no card exists on the account."""
import json, os, sys, urllib.request, urllib.error
HERE = os.path.dirname(__file__); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", ".."))
import gate
from app import claim
def call(label, model, system, user, max_tokens=8000, timeout=300):
    cap = float(os.environ.get("CLAUDE_EXP_CAP_USD", "0") or 0)
    if cap <= 0 or not os.environ.get("ANTHROPIC_API_KEY"): raise RuntimeError("claude exp off: no cap or key")
    est_in = (len(system) + len(user)) // 2 + 500  # conservative for Hebrew/JSON
    est = gate.reserve("claude", model, est_in, max_tokens, cap)
    try: claim.take(str(gate.STATE))  # consumed BEFORE the call
    except Exception as e:
        gate.settle("claude", est, 0.0, {"label": label, "model": model, "error": "no claim: " + str(e)[:80]}); raise
    body = {"model": model, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"})
    entry = {"label": label, "model": model}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: resp = json.load(r)
        u = resp.get("usage", {}); tin = int(u.get("input_tokens", 0)); tout = int(u.get("output_tokens", 0))
        actual = gate.cost(model, tin, tout); entry.update(in_tokens=tin, out_tokens=tout, stop=resp.get("stop_reason"))
        text = "".join(b.get("text", "") for b in resp["content"] if b.get("type") == "text")
    except urllib.error.HTTPError as e:
        det = ""
        try: det = e.read().decode()[:300]
        except Exception: pass
        gate.settle("claude", est, est, {**entry, "error": f"http {e.code} {det}"}); raise RuntimeError(f"claude http {e.code} {det}")
    except Exception as e:
        gate.settle("claude", est, est, {**entry, "error": str(e)[:100]}); raise RuntimeError("claude failed: " + str(e)[:100])
    total = gate.settle("claude", est, actual, entry)
    return text, {"in": tin, "out": tout, "cost_usd": round(actual, 6), "total_usd": total}
