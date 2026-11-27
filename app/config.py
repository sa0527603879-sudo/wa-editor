import os
from dataclasses import dataclass, field

@dataclass
class Settings:
    greenapi_instance: str = field(default_factory=lambda: os.getenv("GREENAPI_INSTANCE_ID", ""))
    greenapi_token: str = field(default_factory=lambda: os.getenv("GREENAPI_API_TOKEN", ""))
    greenapi_media_url: str = field(default_factory=lambda: os.getenv("GREENAPI_MEDIA_URL", "https://media.green-api.com"))
    greenapi_api_url: str = field(default_factory=lambda: os.getenv("GREENAPI_API_URL", "https://api.green-api.com"))
    anthropic_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    gemini_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.8-flash"))
    # Paid Claude planning requires BOTH the key AND an explicit per-approval env
    # flag set after the user approves specific spend. Key presence alone never pays.
    claude_spend_approved: bool = field(default_factory=lambda: os.getenv("CLAUDE_SPEND_APPROVED") == "1")
    # Nominal-USD caps for the Claude branch, set at activation to the exact amount
    # the user approved. Total cap is set strictly below the promotional credit
    # balance observed at activation, so the app stops before promo exhaustion and
    # never depends on the absence of a payment method as the only control.
    claude_daily_cap_usd: float = field(default_factory=lambda: float(os.getenv("CLAUDE_DAILY_CAP_USD", "3.0")))
    claude_total_cap_usd: float = field(default_factory=lambda: float(os.getenv("CLAUDE_TOTAL_CAP_USD", "90.0")))
    # Audit label for the credit scope the approval covered (e.g. "promotional-only").
    claude_credit_scope: str = field(default_factory=lambda: os.getenv("CLAUDE_CREDIT_SCOPE", ""))
    whisper_model: str = field(default_factory=lambda: os.getenv("WHISPER_MODEL", "ivrit-ai/whisper-large-v3-ct2"))
    whisper_compute: str = field(default_factory=lambda: os.getenv("WHISPER_COMPUTE", "int8"))
    editor_chat_id: str = field(default_factory=lambda: os.getenv("EDITOR_CHAT_ID", ""))
    data_dir: str = field(default_factory=lambda: os.getenv("DATA_DIR", "./data"))
    claude_model: str = field(default_factory=lambda: os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5"))
    telegram_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    telegram_api_base: str = field(default_factory=lambda: os.getenv("TELEGRAM_API_BASE", "https://api.telegram.org"))
    telegram_editor_chat_id: str = field(default_factory=lambda: os.getenv("TELEGRAM_EDITOR_CHAT_ID", ""))

    @property
    def greenapi_ready(self) -> bool:
        return bool(self.greenapi_instance and self.greenapi_token)

    @property
    def telegram_ready(self) -> bool:
        return bool(self.telegram_token)

settings = Settings()
