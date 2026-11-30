# Runs the Telegram test bot on the owner's Windows computer.
# Keys come from .env next to this file (git-ignored). Stop with Ctrl+C.
# Make sure the Contabo server bot is OFF first: only one program may poll a bot at a time.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) { throw "Missing .venv - run the setup steps in docs/v2/HANDOFF.md first" }
if (-not (Test-Path ".env")) { throw "Missing .env - copy .env.example to .env and fill WA_TEST_BOT_TOKEN (and ANTHROPIC_API_KEY)" }
$env:PYTHONUTF8 = "1"
& .\.venv\Scripts\python.exe -X utf8 -m editor.bot.test_bot
