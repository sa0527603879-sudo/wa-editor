"""Owner-only animation request path for the Telegram bot (off unless ANIM_BOT_ENABLED=1).
Message format:  אנימציה: <בקשה>\nתסריט: <טקסט הקריינות>
Result goes back only if the audio matched the script (captions_verified_exact); otherwise the owner gets
the mismatch list and no video. CC BY attribution is added when the piper voice was used."""
import os, re, time
from pathlib import Path
ATTRIBUTION = "קול: Piper Hebrew noa (thewh1teagle/piper-he-noa), CC BY 4.0"

def enabled(env=None):
    return (env or os.environ).get("ANIM_BOT_ENABLED") == "1"

def parse(text):
    m = re.match(r"^\s*אנימציה\s*:\s*(.+?)\s*\n\s*תסריט\s*:\s*(.+?)\s*$", text or "", re.S)
    return (m.group(1).strip(), m.group(2).strip()) if m else None

def run(request, script, data_dir):
    import json, subprocess
    work = Path(data_dir) / "anim" / f"job-{int(time.time())}"
    work.mkdir(parents=True, exist_ok=True)
    (work / "script.txt").write_text(script)
    py = os.environ.get("ANIM_RENDER_PY", "/opt/wa-render-venv/bin/python")  # bot venv has no Pillow
    subprocess.run([py, "-m", "app.captions_anim.pipeline", request, str(work / "script.txt"), str(work)],
                   check=True, cwd=os.environ.get("ANIM_CWD", "/opt/wa-editor"), capture_output=True, timeout=1800)
    log = json.loads((work / "log.json").read_text())
    log["caption"] = ATTRIBUTION if str(log.get("tts", "")).startswith("piper") else ""
    return log

def reply_for(log):
    if not log.get("captions_verified_exact"):
        mm = log.get("audio_vs_script", {}).get("mismatches", [])[:5]
        det = "; ".join(f"{m['script']} / {m['heard']}" for m in mm)
        return None, f"הקריינות לא תאמה את התסריט, לכן לא שלחתי סרטון. פערים (תסריט / נשמע): {det}"
    return log["out"], log.get("caption", "")


def claim_message(data_dir, chat_id, message_id):
    """Idempotence: True exactly once per (chat, message). Telegram retries / duplicate deliveries return False."""
    d = Path(data_dir) / "anim" / "seen"; d.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(d / f"{chat_id}-{message_id}", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    os.close(fd); return True
