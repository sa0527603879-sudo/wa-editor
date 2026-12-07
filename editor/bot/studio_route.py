"""Studio route of the test bot: a short clip is edited as ONE reel by the studio engine (editor/engine) instead of the
podcast path (moments -> several reels).

Which route:
- podcast words in the request ("פודקאסט", "רילסים מתוך", "podcast")        -> podcast path (unchanged)
- fashion words ("אופנה", "ויזואלי", "בלי דיבור", "fashion", "runway")       -> fashion mode (0 text, cut to the beat)
- studio words ("סטודיו", "טוקינג", "מדבר למצלמה", "talking")               -> talking-head mode
- otherwise: a video up to STUDIO_MAX_S seconds goes to the studio; there, a clip with almost no speech
  (< SPEECH_WPM words a minute) is fashion and the rest is talking head. Audio-only and longer files stay podcast.
"""
from __future__ import annotations

import os
import random
import re
import subprocess
from pathlib import Path

STUDIO_MAX_S = float(os.environ.get("WA_STUDIO_MAX_S", "180"))
SPEECH_WPM = 40
PODCAST_WORDS = ["פודקאסט", "פרק", "רילסים מתוך", "כמה רילסים", "podcast", "episode"]
FASHION_WORDS = ["אופנה", "ויזואל", "בלי דיבור", "בלי טקסט", "מסלול", "תצוגה", "fashion", "runway", "visual", "luxury visual"]
STUDIO_WORDS = ["סטודיו", "טוקינג", "מדבר למצלמה", "דיבור למצלמה", "טוקינג הד", "talking", "studio"]
FX_DIR = Path(os.environ.get("WA_FX_DIR", str(Path.home() / "Desktop" / "עריכת סרטונים" / "Visuals" / "Mixkit Video FX")))


def _has(text: str, words: list[str]) -> bool:
    t = (text or "").lower()
    return any(w in t for w in words)


def route(raw_request: str, probe: dict) -> str:
    """'podcast' | 'fashion' | 'talking' | 'decide' (studio, but speech decides after the index)."""
    if probe.get("audio_only"):
        return "podcast"
    if _has(raw_request, PODCAST_WORDS):
        return "podcast"
    if _has(raw_request, FASHION_WORDS):
        return "fashion"
    if _has(raw_request, STUDIO_WORDS):
        return "talking"
    return "decide" if probe["duration"] <= STUDIO_MAX_S else "podcast"


def speech_wpm(idx: dict) -> float:
    words = idx["asr"]["words"]
    dur = max(1.0, idx["probe"]["duration"])
    return len(words) / dur * 60


def overlays(n: int = 4, seed: str = "") -> list[str]:
    d = FX_DIR / "Overlays & Light Leaks"
    files = sorted(str(p) for p in d.glob("*.mp4")) if d.exists() else []
    random.Random(seed).shuffle(files)
    return files[:n]


def phone_copy(mp4: Path, limit: int) -> Path:
    """Telegram bots may upload 50 MB: a lighter copy (crf 23) when the master is over the limit."""
    if mp4.stat().st_size <= limit:
        return mp4
    out = mp4.with_name(mp4.stem + "_tg.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp4), "-c:v", "libx264", "-crf", "23", "-preset", "medium",
                    "-c:a", "copy", "-movflags", "+faststart", str(out)], check=True)
    return out


def qa_he(res: dict, mode: str) -> str:
    """The QA result in plain Hebrew for the caption under the reel."""
    post = res.get("post") or {}
    lv = post.get("loudness") or {}
    pre = (res.get("qa_iterations") or [{}])[-1].get("pre", {})
    lines = []
    fixes = len(res.get("qa_iterations") or []) - 1
    if res.get("pass"):
        lines.append("בדיקת איכות: עבר ✅" + (f" (אחרי {fixes} סבבי תיקון)" if fixes > 0 else ""))
    else:
        bad = []
        if not post.get("loudness_ok", True): bad.append("עוצמה")
        if not post.get("seq_fidelity", {}).get("pass", True): bad.append("פגמים בתמונה")
        if not pre.get("pass", True): bad.append("טקסט/סאונד לפני רינדור")
        lines.append("בדיקת איכות: לא עבר ⚠️ " + ", ".join(bad))
    if lv.get("I") is not None:
        lines.append(f"עוצמה {lv['I']} LUFS, שיא {lv['TP']} dBTP")
    if mode == "talking":
        lines.append("הטקסט לא נוגע בגוף" if pre.get("geometry", {}).get("overlap_cells_max", 0) == 0 else "יש טקסט שנוגע בגוף")
        if (post.get("halo") or {}).get("over"):
            lines.append("הילה: המדד האוטומטי לא אמין, בדוק בעין סביב הידיים")
    else:
        lines.append("בלי טקסט, כל חיתוך על ביט" if pre.get("text_ok") and not pre.get("cuts_off_beat") else "בדיקת ביטים/טקסט נכשלה")
    return "\n".join(lines)


def caption(mode: str, tl: dict, res: dict) -> str:
    snd = tl.get("sound") or {}
    mus = snd.get("music") or {}
    head = "סטודיו · דיבור למצלמה" if mode == "talking" else "סטודיו · ויזואלי/אופנה"
    parts = [f"{head} · {tl.get('duration', 0):.0f} שניות"]
    if mode == "talking":
        ed = tl.get("edit") or {}
        comps = len({b["comp"] for b in tl.get("beats", [])})
        parts.append(f"{len(tl.get('beats', []))} משפטים על המסך, {comps} קומפוזיציות, {len({f['family'] for f in tl.get('fonts', [])})} פונטים")
        if ed.get("retakes"): parts.append(f"הורדתי {len(ed['retakes'])} טייקים חוזרים")
        if ed.get("saved_s"): parts.append(f"קיצצתי {ed['saved_s']:.1f} שניות של שתיקות")
    else:
        parts.append(f"{len(tl.get('clips', []))} שוטים" + (" · speed ramp לתוך הדרופ" if any(c.get("ramp") for c in tl.get("clips", [])) else ""))
        if tl.get("rejected_dark"): parts.append(f"פסלתי {len(tl['rejected_dark'])} שוטים כהים מדי")
    if mus: parts.append(f"מוזיקה: {mus.get('title', '?')} ({mus.get('bpm', 0):.0f} BPM)")
    if snd.get("sfx"): parts.append(f"אפקטי סאונד: {len(snd['sfx'])}")
    return "\n".join(parts) + "\n" + qa_he(res, mode)


def run(tg, chat: int, job_dir: Path, src: Path, mode: str, stage, log: dict, idx_path: Path | None, send_limit: int,
        rating_keyboard, register) -> None:
    """Prepare, build, QA loop, render, send. `stage` is the bot's timing/logging wrapper."""
    import json
    from editor.engine import prepare, run as engine
    out = job_dir / "studio"
    if mode == "talking":
        tg.send(chat, "מצב סטודיו: דיבור למצלמה. מפריד אותך מהרקע. זה השלב הכבד: במחשב הזה בערך פי 8 מאורך הקליפ (דקה של וידאו = כ-8 דקות)…")
        sep = job_dir / "sep"
        prep = stage("studio.separate", lambda: prepare.separation(str(src), str(sep)))
        log["studio_prepare"] = prep
        tg.send(chat, "ההפרדה מוכנה. עורך, בודק ומרנדר (בדיקת איכות עם עד 3 סבבי תיקון)…")
        res = stage("studio.edit", lambda: engine.talking(str(src), str(idx_path), str(sep), str(out)))
    else:
        tg.send(chat, "מצב סטודיו: ויזואלי/אופנה, בלי טקסט, חיתוכים על הביט. עורך ומרנדר…")
        res = stage("studio.edit", lambda: engine.fashion_run([str(src)], str(out), overlays=overlays(seed=job_dir.name)))
    log["studio"] = {"mode": mode, "pass": res.get("pass"), "mix": res.get("mix"), "post": {k: v for k, v in (res.get("post") or {}).items() if k != "sheet_times"},
                     "qa_iterations": len(res.get("qa_iterations") or [])}
    tl = json.loads((out / "timeline.json").read_text(encoding="utf-8"))
    mp4 = stage("studio.compress", lambda: phone_copy(out / "reel.mp4", send_limit))
    cap = caption(mode, tl, res)
    key = f"{job_dir.name}/studio"
    sent = stage("studio.send", lambda: tg.send_video(chat, mp4, cap + "\nאיך יצא? דרג 1-5:", reply_markup=rating_keyboard(key)))
    sheet = out / "qa_sheet.png"
    if sheet.exists() and hasattr(tg, "send_photo"):
        try:
            tg.send_photo(chat, sheet, "גיליון 12 פריימים מבדיקת האיכות")
        except Exception:
            pass   # the sheet is a bonus; never fail the job on it
    register(key, (sent.get("result") or {}).get("message_id"), tl, mode)
