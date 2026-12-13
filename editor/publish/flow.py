"""Telegram publishing assistant: the owner sends a video + caption, the bot shows a preview with one button per
connected network, and on "לפרסם" it uploads once to Buffer and posts to Instagram, YouTube and TikTok.

Turned on by BUFFER_API_KEY (WA_PUBLISH=0 turns it off). While it is on, a video goes to publishing unless the
caption asks for editing (EDIT_WORDS) - then the old editor pipeline runs exactly as before.
Nothing is posted without the owner's tap on "לפרסם". The caption is posted as he wrote it; Claude (Haiku, if
ANTHROPIC_API_KEY is set) only suggests the YouTube title, which he sees in the preview."""
import json, os, re, subprocess, threading, time, traceback
from pathlib import Path
from typing import Optional

EDIT_WORDS = ["תערוך", "תערכי", "ערוך", "עריכה", "לערוך", "פודקאסט", "אופנה", "סטודיו", "edit", "podcast", "fashion", "studio"]
SERVICE_HE = {"instagram": "אינסטגרם", "youtube": "יוטיוב", "tiktok": "טיקטוק"}
PENDING: dict[str, dict] = {}        # job -> state of a publish waiting for the owner
AWAIT_CAPTION: dict[int, str] = {}   # chat -> job whose video arrived without a caption
POLL_TOTAL_S, POLL_EVERY_S = 240.0, 15.0   # how long the bot follows each post until the network confirms it

def enabled() -> bool:
    return bool(os.environ.get("BUFFER_API_KEY")) and os.environ.get("WA_PUBLISH", "1") != "0"

def wants_edit(text: str) -> bool:
    t = (text or "").lower()
    return any(w in t for w in EDIT_WORDS)

def is_video_message(msg: dict) -> bool:
    if msg.get("video"):
        return True
    doc = msg.get("document") or {}
    return (doc.get("mime_type") or "").startswith("video/") or bool(re.search(r"\.(mp4|mov|m4v|webm)$", doc.get("file_name") or "", re.I))

def probe(path: Path) -> tuple[int, int, float]:
    """width, height (after rotation), duration in seconds."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:stream_side_data=rotation:stream_tags=rotate:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out); s = (d.get("streams") or [{}])[0]
    w, h = int(s.get("width") or 0), int(s.get("height") or 0)
    rot = str((s.get("tags") or {}).get("rotate") or next((x.get("rotation") for x in s.get("side_data_list") or [] if "rotation" in x), 0))
    if rot.lstrip("-") in ("90", "270"):
        w, h = h, w
    return w, h, float((d.get("format") or {}).get("duration") or 0)

def fallback_title(caption: str) -> str:
    line = next((l.strip() for l in (caption or "").splitlines() if l.strip()), "")
    line = re.sub(r"\s*#\S+", "", line).strip() or "סרטון חדש"
    return line if len(line) <= 95 else line[:92].rsplit(" ", 1)[0] + "..."

def suggest_title(caption: str) -> tuple[str, float]:
    """A short YouTube title from the owner's caption. Claude Haiku when a key is set (a fraction of a cent), else the
    caption's first line. Any error falls back, so publishing never depends on Claude."""
    if not caption.strip() or not os.environ.get("ANTHROPIC_API_KEY"):
        return fallback_title(caption), 0.0
    try:
        from pydantic import BaseModel, Field
        from editor.llm import client
        class Title(BaseModel):
            title_he: str = Field(description="YouTube title in the caption's language, max 70 characters, no hashtags, no emoji spam")
        system = ("Write one YouTube title for a short video from its social caption. Keep the owner's meaning and words; "
                  "do not invent facts. Plain, natural, not clickbait. Same language as the caption.")
        cap = float(os.environ.get("WA_LLM_CAP_USD", "100"))
        t, meta = client.call("publish_title", os.environ.get("WA_UNDERSTAND_MODEL", "claude-haiku-5-5"), system, caption[:1500], Title, cap,
                              max_tokens=300, effort="low")
        return (t.title_he.strip()[:100] or fallback_title(caption)), float(meta.get("cost_usd", 0.0))
    except Exception:
        traceback.print_exc()
        return fallback_title(caption), 0.0

def keyboard(job: str) -> dict:
    st = PENDING[job]; row = []
    for ch in st["channels"]:
        on = ch["id"] in st["selected"]
        row.append({"text": ("✅ " if on else "⬜ ") + SERVICE_HE.get(ch["service"], ch["service"]), "callback_data": f"u|{job}|t{st['channels'].index(ch)}"})
    return {"inline_keyboard": [row, [{"text": "🚀 לפרסם", "callback_data": f"u|{job}|go"}, {"text": "ביטול", "callback_data": f"u|{job}|x"}]]}

def preview_text(job: str) -> str:
    st = PENDING[job]
    kind = "Short" if st["short"] else "סרטון רגיל"
    return (f"מוכן לפרסום:\n\nכיתוב:\n{st['caption'] or '(בלי כיתוב)'}\n\nכותרת ביוטיוב ({kind}): {st['title']}\n\n"
            "סמן לאן להעלות ולחץ לפרסם. לשינוי הכיתוב שלח טקסט חדש בתשובה להודעה הזו. לשינוי הכותרת כתוב: כותרת: ...")

def send_preview(tg, job: str):
    st = PENDING[job]
    m = tg.send(st["chat"], preview_text(job), reply_markup=keyboard(job))
    st["preview_id"] = m.get("message_id") if isinstance(m, dict) else None

def start(tg, chat: int, job_dir: Path, src: Path, caption: str):
    """Called after the video is downloaded. Checks Buffer, then asks for a caption or shows the preview."""
    from editor.publish.buffer import Buffer, BufferError
    try:
        chans = Buffer().channels()
    except BufferError as e:
        tg.send(chat, f"לא הצלחתי להתחבר לבאפר: {e}"); return
    if not chans:
        tg.send(chat, "אין עדיין רשתות מחוברות בבאפר. חבר את אינסטגרם, יוטיוב וטיקטוק ב-publish.buffer.com ושלח את הסרטון שוב."); return
    try:
        w, h, dur = probe(src)
    except Exception:
        w, h, dur = 0, 0, 0.0
    job = job_dir.name
    PENDING[job] = dict(chat=chat, src=str(src), dir=str(job_dir), caption=caption.strip(), title="", channels=chans,
                        selected={c["id"] for c in chans}, short=bool(h >= w and 0 < dur <= 180), duration=dur, created=time.time())
    if not caption.strip():
        AWAIT_CAPTION[chat] = job
        tg.send(chat, "קיבלתי את הסרטון. מה הכיתוב שיעלה איתו?"); return
    PENDING[job]["title"], _ = suggest_title(caption)
    send_preview(tg, job)

def _latest_job(chat: int) -> Optional[str]:
    jobs = [j for j, st in PENDING.items() if st["chat"] == chat and not st.get("sent")]
    return max(jobs, key=lambda j: PENDING[j]["created"]) if jobs else None

def on_text(tg, msg: dict) -> bool:
    """Caption for a waiting video, a new caption (reply to the preview) or 'כותרת: ...'. True if consumed."""
    chat = msg.get("chat", {}).get("id"); text = (msg.get("text") or "").strip()
    if not text or text.startswith("/"):
        return False
    if chat in AWAIT_CAPTION:
        job = AWAIT_CAPTION.pop(chat)
        if job in PENDING:
            PENDING[job]["caption"] = text; PENDING[job]["title"], _ = suggest_title(text); send_preview(tg, job); return True
    m = re.match(r"^\s*כותרת\s*[:：]\s*(.+)$", text, re.S)
    job = _latest_job(chat)
    if m and job:
        PENDING[job]["title"] = m.group(1).strip()[:100]; send_preview(tg, job); return True
    reply_to = (msg.get("reply_to_message") or {}).get("message_id")
    for j, st in PENDING.items():
        if reply_to and st.get("preview_id") == reply_to and not st.get("sent"):
            st["caption"] = text; st["title"], _ = suggest_title(text); send_preview(tg, j); return True
    return False

def on_callback(tg, cq: dict, job: str, what: str):
    chat = cq["message"]["chat"]["id"]; st = PENDING.get(job)
    if not st or st.get("sent"):
        tg.call("answerCallbackQuery", callback_query_id=cq["id"], text="הפרסום הזה כבר לא פעיל"); return
    if what == "x":
        PENDING.pop(job, None); AWAIT_CAPTION.pop(chat, None)
        tg.call("answerCallbackQuery", callback_query_id=cq["id"], text="בוטל"); tg.send(chat, "בוטל. לא עלה כלום."); return
    if what.startswith("t") and what[1:].isdigit():
        i = int(what[1:])
        if i < len(st["channels"]):
            cid = st["channels"][i]["id"]; st["selected"] ^= {cid}
        tg.call("answerCallbackQuery", callback_query_id=cq["id"])
        try:
            tg.call("editMessageReplyMarkup", chat_id=chat, message_id=cq["message"]["message_id"], reply_markup=json.dumps(keyboard(job)))
        except Exception:
            pass
        return
    if what == "go":
        if not st["selected"]:
            tg.call("answerCallbackQuery", callback_query_id=cq["id"], text="לא סימנת אף רשת"); return
        st["sent"] = True
        tg.call("answerCallbackQuery", callback_query_id=cq["id"], text="מעלה")
        threading.Thread(target=publish, args=(tg, job), daemon=True).start()

def publish(tg, job: str):
    poll_total_s, poll_every_s = POLL_TOTAL_S, POLL_EVERY_S
    from editor.publish.buffer import Buffer, BufferError, metadata_for
    st = PENDING[job]; chat = st["chat"]; log = dict(job=job, started=time.strftime("%Y-%m-%d %H:%M:%S"), posts=[])
    chosen = [c for c in st["channels"] if c["id"] in st["selected"]]
    tg.send(chat, "מעלה ל" + ", ".join(SERVICE_HE.get(c["service"], c["service"]) for c in chosen) + "...")
    try:
        b = Buffer(); asset = b.upload(Path(st["src"]))
    except Exception as e:
        tg.send(chat, f"ההעלאה לבאפר נכשלה: {str(e)[:300]}"); st["sent"] = False; return
    for ch in chosen:
        try:
            pid = b.create_post(ch["id"], st["caption"], asset, metadata_for(ch["service"], st["title"], st["short"]))
            log["posts"].append(dict(service=ch["service"], post_id=pid))
        except Exception as e:
            log["posts"].append(dict(service=ch["service"], error=str(e)[:300]))
    t0 = time.time()
    while time.time() - t0 < poll_total_s and any(p.get("post_id") and p.get("status") not in ("sent", "error") for p in log["posts"]):
        time.sleep(poll_every_s)
        for p in log["posts"]:
            if p.get("post_id") and p.get("status") not in ("sent", "error"):
                try:
                    p.update(b.post_status(p["post_id"]))
                except BufferError as e:
                    p["status_error"] = str(e)[:200]
    lines = []
    for p in log["posts"]:
        name = SERVICE_HE.get(p["service"], p["service"])
        if p.get("error"):
            lines.append(f"{name}: נכשל. {p['error']}")
        elif p.get("status") == "sent":
            lines.append(f"{name}: עלה. {p.get('link') or ''}".strip())
        elif p.get("status") == "error":
            lines.append(f"{name}: הרשת דחתה. {p.get('error') or ''}".strip())
        else:
            lines.append(f"{name}: נשלח לבאפר ועדיין בהעלאה. אפשר לראות ב-publish.buffer.com")
    tg.send(chat, "\n".join(lines))
    try:
        (Path(st["dir"]) / "publish.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass
    PENDING.pop(job, None)
