"""Per-run provider claim. A claim is the supervisor's record that, right now,
a fresh console check showed the promo-only scope (no card, no purchased
credit) and ONE run is allowed. take() consumes it atomically BEFORE the
provider call, so a crash, retry or second request can never reuse it. No
claim, expired claim or wrong scope -> fail closed. Claims hold no secrets."""
import fcntl, json, os, time
from pathlib import Path

CLAIM_TTL_S = 30 * 60

def _path(data_dir) -> Path:
    return Path(data_dir) / "claude-claim.json"

def issue(data_dir, verified_at_iso: str, note: str = "", scope: str = "promotional-only", now=None):
    now = time.time() if now is None else now
    d = {"scope": scope, "verified_at": verified_at_iso, "issued": now, "expires": now + CLAIM_TTL_S,
         "runs": 1, "note": note[:200]}
    _path(data_dir).write_text(json.dumps(d))
    os.chmod(_path(data_dir), 0o600)
    return d

def peek(data_dir, now=None):
    p = _path(data_dir)
    if not p.exists():
        return None
    now = time.time() if now is None else now
    try:
        d = json.loads(p.read_text())
    except Exception:
        return None
    if d.get("scope") != "promotional-only" or d.get("runs", 0) < 1 or now > d.get("expires", 0):
        return None
    return d

def take(data_dir, now=None) -> dict:
    p = _path(data_dir)
    lock = p.with_suffix(".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    with open(lock, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        d = peek(data_dir, now)
        if d is None:
            p.unlink(missing_ok=True)
            raise RuntimeError("no valid per-run provider claim: Claude is off until a supervised verification issues one")
        p.unlink(missing_ok=True)  # consumed before the call, never after
        return d

if __name__ == "__main__":  # supervisor CLI: python -m app.claim issue <data_dir> <verified_at_iso> [note]
    import sys
    if len(sys.argv) >= 4 and sys.argv[1] == "issue":
        print(json.dumps(issue(sys.argv[2], sys.argv[3], " ".join(sys.argv[4:]))))
