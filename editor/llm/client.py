"""Claude calls with a hard dollar cap. Every call: reserve worst case -> call -> settle with real usage -> log.
The cap is per calendar month (data/llm/ledger-YYYY-MM.json; the owner's budget frame is monthly).
Raises BudgetExceeded BEFORE a call that could cross it. Key comes from ANTHROPIC_API_KEY in the environment only.
Works on Linux and Windows (file lock via fcntl or msvcrt)."""
import contextlib, json, os, time
from pathlib import Path
import anthropic

ROOT = Path(__file__).resolve().parents[2]
LLM_DIR = ROOT / "data" / "llm"
LEDGER = LLM_DIR / f"ledger-{time.strftime('%Y-%m')}.json"   # monthly; computed at import (bot restarts are frequent)
LOG = LLM_DIR / "calls.jsonl"

@contextlib.contextmanager
def _file_lock(path: Path):
    with open(path, "a+") as lf:
        if os.name == "nt":
            import msvcrt
            lf.seek(0)
            while True:
                try:
                    msvcrt.locking(lf.fileno(), msvcrt.LK_LOCK, 1); break
                except OSError:
                    time.sleep(0.1)
            try:
                yield
            finally:
                lf.seek(0); msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lf, fcntl.LOCK_EX)
            yield
# USD per 1M tokens (input, output). Source: Anthropic price list cached 2026-11-03 (claude-api skill).
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0)}

class BudgetExceeded(RuntimeError):
    pass

def cost(model: str, tin: int, tout: int) -> float:
    pi, po = PRICES[model]
    return (tin * pi + tout * po) / 1e6

def _locked(fn):
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with _file_lock(LEDGER.with_suffix(".lock")):
        d = json.loads(LEDGER.read_text()) if LEDGER.exists() else {"spent_usd": 0.0, "reserved_usd": 0.0, "calls": 0}
        out = fn(d); LEDGER.write_text(json.dumps(d)); return out

STALE_S = 15 * 60   # a reservation older than this belongs to a process that died mid-call (never settled)

def _expire(d):
    """Drop stale reservations and recompute reserved_usd (also migrates ledgers written before per-call ids)."""
    now = time.time(); d["open"] = {k: v for k, v in d.get("open", {}).items() if now - v[1] < STALE_S}
    d["reserved_usd"] = round(sum(v[0] for v in d["open"].values()), 6)

def spent() -> float:
    return json.loads(LEDGER.read_text())["spent_usd"] if LEDGER.exists() else 0.0

def call(label: str, model: str, system: str, user_content, schema, cap_usd: float, max_tokens: int = 8000, effort: str | None = None):
    """Structured-output call. `schema` is a pydantic model. Returns (parsed, meta)."""
    client = anthropic.Anthropic()
    msgs = [{"role": "user", "content": user_content}]
    tin = client.messages.count_tokens(model=model, system=system, messages=msgs).input_tokens  # free endpoint
    worst = cost(model, tin, max_tokens); rid = f"{os.getpid()}-{time.time_ns()}"
    def reserve(d):
        _expire(d)
        if d["spent_usd"] + d["reserved_usd"] + worst > cap_usd:
            raise BudgetExceeded(f"cap ${cap_usd:.2f}: spent ${d['spent_usd']:.4f} + worst-case ${worst:.4f}")
        d.setdefault("open", {})[rid] = [worst, time.time()]; d["reserved_usd"] = sum(v[0] for v in d["open"].values())
    _locked(reserve)
    t0 = time.time(); usage = None; entry = {"label": label, "model": model, "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    try:
        kw = dict(model=model, max_tokens=max_tokens, system=system, messages=msgs, output_format=schema)
        if effort:
            kw["output_config"] = {"effort": effort}
        with client.messages.stream(**kw) as stream:
            resp = stream.get_final_message()
        usage = resp.usage
        if resp.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"stop_reason={resp.stop_reason}")
        parsed = resp.parsed_output
        return parsed, entry
    finally:
        actual = cost(model, usage.input_tokens + (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0), usage.output_tokens) if usage else worst
        def settle(d):
            d.setdefault("open", {}).pop(rid, None); _expire(d)
            d["spent_usd"] = round(d["spent_usd"] + actual, 6); d["calls"] += 1
            return d["spent_usd"]
        total = _locked(settle)
        entry.update(in_tokens=usage.input_tokens if usage else None, out_tokens=usage.output_tokens if usage else None,
                     cost_usd=round(actual, 6), total_usd=total, seconds=round(time.time() - t0, 1), billed_as="actual" if usage else "worst-case (no usage returned)")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
