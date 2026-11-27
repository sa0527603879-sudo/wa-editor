"""Hardening: webhook auth, idempotency, SSRF guard, spend cap, job journal."""
import json, time
from pathlib import Path
from urllib.parse import urlparse

ALLOWED_MEDIA_HOSTS = ("api.telegram.org", "127.0.0.1", "localhost")

def check_media_url(url: str):
    host = urlparse(url).hostname or ""
    if not any(host == h or host.endswith("." + h) for h in ALLOWED_MEDIA_HOSTS):
        raise ValueError(f"download URL host not allowed: {host}")
    if urlparse(url).scheme != "https" and host not in ("127.0.0.1", "localhost"):
        raise ValueError("download URL must be https")

class Idempotency:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "processed.json"
        self.seen = set(json.loads(self.path.read_text())) if self.path.exists() else set()

    def is_new(self, message_id: str) -> bool:
        if message_id in self.seen:
            return False
        self.seen.add(message_id)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(sorted(self.seen)[-5000:]))
        return True

class SpendCap:
    """Hard daily cap on paid planner API calls. Exceeding raises, never silently passes."""
    def __init__(self, data_dir: Path, max_calls_per_day: int = 50):
        self.path = data_dir / "spend.json"
        self.cap = max_calls_per_day

    def consume(self):
        today = time.strftime("%Y-%m-%d")
        d = json.loads(self.path.read_text()) if self.path.exists() else {}
        n = d.get(today, 0)
        if n >= self.cap:
            raise RuntimeError(f"daily planner call cap reached ({self.cap})")
        d[today] = n + 1
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(d))
        return d[today]

class JobJournal:
    def __init__(self, data_dir: Path):
        self.dir = data_dir / "jobs"
        self.dir.mkdir(parents=True, exist_ok=True)

    def write(self, job_id: str, status: str, extra: dict = None):
        (self.dir / f"{job_id}.json").write_text(json.dumps(
            {"id": job_id, "status": status, "ts": time.time(), **(extra or {})}, ensure_ascii=False))

    def interrupted(self):
        out = []
        for f in self.dir.glob("*.json"):
            j = json.loads(f.read_text())
            if j["status"] == "running":
                out.append(j)
                self.write(j["id"], "interrupted")
        return out
