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
