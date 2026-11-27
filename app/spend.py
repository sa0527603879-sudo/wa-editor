"""Dollar-denominated spend control for paid model APIs.
Call-count is NOT a budget: this tracks estimated USD from actual token usage
returned by the API, with conservative pre-call estimates as the gate.
Hard caps raise; they never silently allow overspend."""
import json, time
from pathlib import Path

# USD per 1M tokens (input, output). Conservative defaults; override via env on deploy.
PRICES = {
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.0, 20.0),
    # Official paid-tier list price, ai.google.dev/gemini-api/docs/pricing (output incl. thinking)
    "gemini-3.5-flash": (1.5, 9.0),
}
DEFAULT_PRECALL_INPUT_TOKENS = 60_000   # skills context + transcript + frames
DEFAULT_PRECALL_OUTPUT_TOKENS = 4_096

class DollarSpendCap:
    def __init__(self, data_dir: Path, daily_cap_usd: float = 3.0, total_cap_usd: float = 90.0):
        self.path = data_dir / "spend.json"
        self.daily_cap = daily_cap_usd
        self.total_cap = total_cap_usd  # stays under the user's $100 credit by default

    def _load(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {"days": {}, "total_usd": 0.0}

    def _save(self, d):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(d, indent=1))

    @staticmethod
    def _cost(model: str, in_tok: int, out_tok: int) -> float:
        pi, po = PRICES.get(model, (5.0, 25.0))  # unknown model => conservative high rate
        return (in_tok * pi + out_tok * po) / 1_000_000

    def gate(self, model: str, est_input: int = DEFAULT_PRECALL_INPUT_TOKENS, est_output: int = DEFAULT_PRECALL_OUTPUT_TOKENS):
        est = self._cost(model, est_input, est_output)
        d = self._load()
        today = time.strftime("%Y-%m-%d")
        spent_today = d["days"].get(today, 0.0)
        if spent_today + est > self.daily_cap:
            raise RuntimeError(f"daily spend cap: ${spent_today:.3f}+${est:.3f} > ${self.daily_cap}")
        if d["total_usd"] + est > self.total_cap:
            raise RuntimeError(f"total spend cap: ${d['total_usd']:.3f}+${est:.3f} > ${self.total_cap}")
        return est

    def record(self, model: str, input_tokens: int, output_tokens: int) -> float:
        cost = self._cost(model, input_tokens, output_tokens)
        d = self._load()
        today = time.strftime("%Y-%m-%d")
        d["days"][today] = round(d["days"].get(today, 0.0) + cost, 5)
        d["total_usd"] = round(d["total_usd"] + cost, 5)
        self._save(d)
        return cost


# --- Promotional-only reservation gate (worst-case, expiry, staleness) -------
import fcntl, os, uuid
from datetime import datetime, timezone


def _parse_ts(s: str):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


class PromotionalGate:
    """Reservation-based gate for a promotional-credit-only scope.
    Every call RESERVES its worst-case nominal cost (real prompt-size estimate,
    max output tokens, current model price) before the API request; concurrent
    calls each see the other's outstanding reservation. settle() replaces the
    reservation with actual usage; fail() keeps the worst case as spend, so a
    call whose billing outcome is unknown is never under-counted. The gate
    fails closed after the wall-clock promo expiry and whenever the observed
    provider balance verification is stale."""

    def __init__(self, data_dir: Path, daily_cap_usd: float, total_cap_usd: float,
                 promo_expires_at: str = "", credit_scope: str = "",
                 balance_verified_at: str = "", balance_max_age_hours: float = 24.0):
        self.cap = DollarSpendCap(data_dir, daily_cap_usd, total_cap_usd)
        self.promo_expires_at = _parse_ts(promo_expires_at)
        self.credit_scope = credit_scope
        self.balance_verified_at = _parse_ts(balance_verified_at)
        self.balance_max_age_hours = balance_max_age_hours

    def _locked(self, fn):
        lock_path = self.cap.path.with_suffix(".lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_path, "w") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            try:
                return fn()
            finally:
                fcntl.flock(lf, fcntl.LOCK_UN)

    def _prechecks(self):
        now = datetime.now(timezone.utc)
        if self.credit_scope == "promotional-only":
            if self.promo_expires_at is None:
                raise RuntimeError("promotional-only scope requires CLAUDE_PROMO_EXPIRES_AT")
            exp = self.promo_expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if now >= exp:
                raise RuntimeError(f"promotional credit hard-stop reached ({exp.isoformat()}); Claude branch disabled")
            bv = self.balance_verified_at
            if bv is None:
                raise RuntimeError("promotional-only scope requires a fresh observed provider balance (CLAUDE_BALANCE_VERIFIED_AT unset)")
            if bv.tzinfo is None:
                bv = bv.replace(tzinfo=timezone.utc)
            age_h = (now - bv).total_seconds() / 3600.0
            if age_h > self.balance_max_age_hours:
                raise RuntimeError(f"provider balance verification stale ({age_h:.1f}h > {self.balance_max_age_hours}h); failing closed")

    def reserve(self, model: str, est_input: int, max_output: int) -> str:
        def _do():
            self._prechecks()
            d = self.cap._load()
            d.setdefault("reservations", {})
            worst = DollarSpendCap._cost(model, est_input, max_output)
            outstanding = sum(r["worst_usd"] for r in d["reservations"].values())
            today = time.strftime("%Y-%m-%d")
            spent_today = d["days"].get(today, 0.0)
            reserved_today = sum(r["worst_usd"] for r in d["reservations"].values()
                                 if r.get("day") == today)
            if spent_today + reserved_today + worst > self.cap.daily_cap:
                raise RuntimeError(f"daily cap incl. reservations: ${spent_today:.3f}+${reserved_today:.3f}+${worst:.3f} > ${self.cap.daily_cap}")
            if d["total_usd"] + outstanding + worst > self.cap.total_cap:
                raise RuntimeError(f"total cap incl. reservations: ${d['total_usd']:.3f}+${outstanding:.3f}+${worst:.3f} > ${self.cap.total_cap}")
            rid = uuid.uuid4().hex[:12]
            d["reservations"][rid] = {"model": model, "worst_usd": worst, "day": today,
                                      "ts": datetime.now(timezone.utc).isoformat()}
            self.cap._save(d)
            return rid
        return self._locked(_do)

    def settle(self, rid: str, model: str, input_tokens: int, output_tokens: int) -> float:
        def _do():
            d = self.cap._load()
            d.get("reservations", {}).pop(rid, None)
            self.cap._save(d)
            return self.cap.record(model, input_tokens, output_tokens)
        return self._locked(_do)

    def fail(self, rid: str) -> None:
        """Unknown billing outcome: count the full worst-case reservation as spend."""
        def _do():
            d = self.cap._load()
            r = d.get("reservations", {}).pop(rid, None)
            if r:
                today = time.strftime("%Y-%m-%d")
                d["days"][today] = round(d["days"].get(today, 0.0) + r["worst_usd"], 5)
                d["total_usd"] = round(d["total_usd"] + r["worst_usd"], 5)
                d["failed_worst_usd"] = round(d.get("failed_worst_usd", 0.0) + r["worst_usd"], 5)
                self.cap._save(d)
        return self._locked(_do)


class PaidGeminiGate(PromotionalGate):
    """Hard app-side budget for the paid Gemini key. Fails closed unless an
    explicit total cap > 0 is configured (GEMINI_PAID_TOTAL_CAP_USD, set only to
    the amount the user approved) and the model has an official price in PRICES.
    Worst-case reservation (prompt estimate + max output incl. thinking) is made
    BEFORE the call; unknown outcomes count as the full reservation. Separate
    ledger file from Claude. The provider's own cap lags ~10 minutes, so this
    gate is the per-call control; it is not project-wide."""

    def __init__(self, data_dir: Path, total_cap_usd: float, daily_cap_usd: float = None):
        super().__init__(data_dir, daily_cap_usd if daily_cap_usd is not None else total_cap_usd, total_cap_usd)
        self.cap.path = data_dir / "spend-gemini.json"

    def _prechecks(self):
        if not (self.cap.total_cap > 0):
            raise RuntimeError("paid Gemini budget not set (GEMINI_PAID_TOTAL_CAP_USD must be > 0)")

    def reserve(self, model: str, est_input: int, max_output: int) -> str:
        if model not in PRICES:
            raise RuntimeError(f"no official price for model {model!r}; paid Gemini fails closed")
        return super().reserve(model, est_input, max_output)
