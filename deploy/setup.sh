#!/usr/bin/env bash
# wa-editor server setup (Ubuntu 24.04, Contabo VPS 4). Idempotent. Run as root or with sudo.
set -euo pipefail
APP=/opt/wa-editor
DATA=/var/lib/wa-editor

apt-get update -y
apt-get install -y ffmpeg python3 python3-venv python3-pip git fonts-noto-core

mkdir -p "$APP" "$DATA"
# Code arrives as a git bundle (wa-editor.bundle) uploaded next to this script:
if [ ! -d "$APP/.git" ]; then
  git clone "$(dirname "$0")/wa-editor.bundle" "$APP"
else
  git -C "$APP" pull --ff-only
fi

python3 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install --upgrade pip
"$APP/.venv/bin/pip" install -r "$APP/requirements.txt"

# Hebrew whisper model downloads on first use (~3GB for ivrit-ai/whisper-large-v3-ct2).
# Pre-download at setup so the first edit is not slow:
WHISPER_MODEL="${WHISPER_MODEL:-ivrit-ai/whisper-large-v3-ct2}" "$APP/.venv/bin/python" - <<'PY'
import os
from faster_whisper import WhisperModel
WhisperModel(os.environ["WHISPER_MODEL"], device="cpu", compute_type="int8")
print("whisper model cached")
PY

# Runtime env lives in /etc/wa-editor.env (chmod 600): TELEGRAM_BOT_TOKEN,
# TELEGRAM_EDITOR_CHAT_ID (owner's verified Telegram user id: 8589910216 - grounded
# 2026-11-27 from the owner's authenticated web.telegram.org session, user_auth.id;
#  private-chat chat_id equals the user id), ANTHROPIC_API_KEY/GEMINI_API_KEY, DATA_DIR...
# Never commit it, never paste secrets in chat.
cat > /etc/systemd/system/wa-editor.service <<UNIT
[Unit]
Description=wa-editor Telegram bot (polling)
After=network-online.target
[Service]
EnvironmentFile=/etc/wa-editor.env
WorkingDirectory=$APP
ExecStart=$APP/.venv/bin/python -m app.tg_poller
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
echo "Setup done. Next: write /etc/wa-editor.env (chmod 600), then: systemctl enable --now wa-editor"
echo "Large-file mode (>20MB intake / >50MB output) needs the local Bot API server: see DEPLOY-he.md section 'שרת Bot API מקומי'."
