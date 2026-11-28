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
    if m: return (m.group(1).strip(), m.group(2).strip())
    m = re.match(r"^\s*תיקון\s*:\s*(.+?)\s*$", text or "", re.S)  # revise the last animation of this chat
    if m: return ("REVISE:" + m.group(1).strip(), None)
    m = re.match(r"^\s*אנימציה\s*:\s*([^\n]+?)\s*$", text or "")  # short request only: the bot writes the script
    return (m.group(1).strip(), None) if m else None

VOICE_ORDER = {"female": "edge:he-IL-HilaNeural,edge:he-IL-AvriNeural,gtts,piper", "male": "edge:he-IL-AvriNeural,edge:he-IL-HilaNeural,gtts,piper"}

def apply_revision(instr, last):
    """last: {"request","script","voice"} of the previous job. Returns (request, script, voice). Instruction words:
    a new script after 'תסריט:'; 'אישה/נשי' or 'גבר/גברי' picks the voice; anything else is appended to the request
    (the planner reads character/setting from the request first, e.g. 'חתול', 'בלילה', 'בים')."""
    voice = last.get("voice"); script = last["script"]; req = last["request"]
    m = re.search(r"תסריט\s*:\s*(.+)$", instr, re.S)
    if m: script = m.group(1).strip(); instr = instr[:m.start()]
    if re.search(r"דואט|דיאלוג|שיחה|שאלה ותשובה", instr): voice = "duet"
    elif re.search(r"אישה|אשה|נשי|נשית", instr): voice = "female"
    elif re.search(r"גבר|גברי", instr): voice = "male"
    rest = re.sub(r"דואט|דיאלוג|שיחה|אישה|אשה|נשי|נשית|גברי|גבר|קול", " ", instr).strip(" ,.")
    return (req + " " + rest).strip(), script, voice

def run(request, script, data_dir):
    import json, subprocess
    voice = None
    if request.startswith("REVISE:"):
        lastp = Path(data_dir) / "anim" / "last.json"
        if not lastp.exists(): raise RuntimeError("אין אנימציה קודמת לתקן")
        request, script, voice = apply_revision(request[7:], json.loads(lastp.read_text()))
    work = Path(data_dir) / "anim" / f"job-{int(time.time())}"
    work.mkdir(parents=True, exist_ok=True)
    auto = script is None
    if auto:
        from app.captions_anim import planner
        voice = voice or ("duet" if re.search(r"דואט|דיאלוג|שיחה|גבר ואישה", request) else "female" if re.search(r"קול נשי|קול אישה", request) else "male" if re.search(r"קול גברי|קול גבר", request) else None)
        script = planner.write_dialogue_offline(request) if voice == "duet" else planner.write_story_offline(request)
    (work / "script.txt").write_text(script)
    py = os.environ.get("ANIM_RENDER_PY", "/opt/wa-render-venv/bin/python")  # bot venv has no Pillow
    env = dict(os.environ)
    if voice in ("male", "female", "duet"): env["ANIM_VOICE_GENDER"] = voice if voice != "duet" else "female"
    if voice in VOICE_ORDER and not os.environ.get("GEMINI_TTS_APPROVED"): env["ANIM_TTS_ORDER"] = VOICE_ORDER[voice]
    (Path(data_dir) / "anim" / "last.json").write_text(json.dumps({"request": request, "script": script, "voice": voice}, ensure_ascii=False))
    subprocess.run([py, "-m", "app.captions_anim.pipeline", request, str(work / "script.txt"), str(work)],
                   check=True, env=env, cwd=os.environ.get("ANIM_CWD", "/opt/wa-editor"), capture_output=True, timeout=1800)
    log = json.loads((work / "log.json").read_text())
    log["script_source"] = "offline-template" if auto else "supplied"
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
