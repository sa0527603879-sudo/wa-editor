"""Dollar-cap gate for the experiment. Reserve worst case BEFORE the call, settle with real usage, log every call.
Approved caps (user, WhatsApp 2026-11-29 02:37): Gemini $0.30 TOTAL, Claude $1.00 TOTAL (existing executor credit only).
Keys: process env only, never printed or written. Fail closed on any doubt."""
import fcntl, json, os, time
from pathlib import Path
STATE = Path(os.environ.get("EXP_STATE", Path(__file__).resolve().parent.parent / "state"))
PRICES = {  # USD per 1M tokens (in, out); official pages read 2026-11-29
    "gemini-3.8-flash": (0.75, 3.75),   # through 2026-12-31
    "claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0),
}
def _files(provider):
    STATE.mkdir(parents=True, exist_ok=True)
    return STATE / f"{provider}-spend.json", STATE / f"{provider}-calls.jsonl", STATE / f"{provider}.lock"
def cost(model, tin, tout):
    pi, po = PRICES[model]; return (tin * pi + tout * po) / 1e6
def reserve(provider, model, est_in, est_out, cap):
    sp, log, lock = _files(provider); est = cost(model, est_in, est_out)
    with open(lock, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        d = json.loads(sp.read_text()) if sp.exists() else {"total_usd": 0.0, "calls": 0}
        if d["total_usd"] + est > cap: raise RuntimeError(f"{provider} cap: ${d['total_usd']:.4f} + worst ${est:.4f} > ${cap:.2f}")
        d["total_usd"] = round(d["total_usd"] + est, 6); d["calls"] += 1; sp.write_text(json.dumps(d))
    return est
def settle(provider, est, actual, entry):
    sp, log, lock = _files(provider)
    with open(lock, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        d = json.loads(sp.read_text()); d["total_usd"] = round(d["total_usd"] - est + actual, 6); sp.write_text(json.dumps(d))
        entry.update(cost_usd=round(actual, 6), total_usd=d["total_usd"], ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        with open(log, "a") as f: f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return d["total_usd"]
