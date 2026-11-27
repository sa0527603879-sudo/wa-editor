"""Provider job queue. A free-form request that needs a paid/promo provider is
queued ONLY after the owner's one-shot approval. The job holds no secrets. A
supervisor (fresh console verification + per-run claim + key injected into the
worker process env only) runs it; the result goes back to the owner's chat."""
import json, time, uuid
from pathlib import Path

def _dir(data_dir) -> Path:
    d = Path(data_dir) / "queue"; d.mkdir(parents=True, exist_ok=True); return d

def enqueue(data_dir, chat_id, instruction, provider, video=None, project=None, est_usd=0.30, approval=None) -> str:
    jid = "job-" + uuid.uuid4().hex[:10]
    (_dir(data_dir) / f"{jid}.json").write_text(json.dumps({
        "id": jid, "chat_id": str(chat_id), "instruction": instruction, "provider": provider,
        "video": str(video) if video else None, "project": str(project) if project else None,
        "est_usd": est_usd, "approval": approval, "status": "approved_waiting", "created": time.time()}, ensure_ascii=False))
    return jid

def load(data_dir, jid) -> dict:
    return json.loads((_dir(data_dir) / f"{jid}.json").read_text())

def set_status(data_dir, jid, status, **extra):
    d = load(data_dir, jid); d["status"] = status; d.update(extra)
    (_dir(data_dir) / f"{jid}.json").write_text(json.dumps(d, ensure_ascii=False))

def pending(data_dir):
    out = []
    for p in sorted(_dir(data_dir).glob("job-*.json")):
        d = json.loads(p.read_text())
        if d.get("status") == "approved_waiting":
            out.append(d)
    return out
