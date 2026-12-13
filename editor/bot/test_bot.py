"""Telegram TEST bot for the v2 engine. Separate from the live bot (app/): own token, own data dir, owner only.
Runs by long polling (no public URL). Every stage is the real system; nothing is edited by hand.

  python -X utf8 -m editor.bot.test_bot        (Windows: run_bot.ps1 does this with the local .venv)
Env (from the environment or the git-ignored .env): WA_TEST_BOT_TOKEN (required), WA_TEST_BOT_OWNER (Telegram user id,
default the owner's), TELEGRAM_API_BASE (default https://api.telegram.org; a mock server in tests), ANTHROPIC_API_KEY
(optional: Claude picks moments + hooks, capped by WA_LLM_CAP_USD per month), WA_LLM_MODEL.
Learning loop: every reel gets 1-5 rating buttons; after a rating the bot asks for a free comment (a text reply to a
reel also counts). Feedback is stored by editor.feedback.store and fed into the next jobs (Claude prompt, default style)."""
import json, os, re, shutil, subprocess, threading, time, traceback, queue, urllib.parse
from pathlib import Path
from editor import env as _env
_env.load()
import httpx
from editor.feedback import store as fb

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "bot"
API = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
TOKEN = os.environ.get("WA_TEST_BOT_TOKEN", "")
OWNER = int(os.environ.get("WA_TEST_BOT_OWNER", "8589910216"))
LOCAL_API = not API.startswith("https://api.telegram.org")   # local telegram-bot-api server (--local): files up to 2 GB
CLOUD_GETFILE_LIMIT = (2000 if LOCAL_API else 20) * 1024 * 1024
SEND_LIMIT = (1900 if LOCAL_API else 49) * 1024 * 1024

STYLE_WORDS = [("luxury-minimal", ["יוקרת", "מינימל", "אלגנט", "luxury", "minimal", "premium"]),
               ("viral-bold", ["ויראל", "אנרג", "נועז", "קצב", "viral", "bold", "energetic", "tiktok", "טיקטוק"]),
               ("cinematic", ["קולנוע", "דרמט", "cinematic", "film"])]

def parse_request(text: str) -> dict:
    """Free-form Hebrew/English request -> what the system will do. Unknown wording falls back to defaults and says so."""
    t = (text or "").lower(); notes = []
    unit = r"(?:רילס|רילים|ריל|סרטונים|סרטוני|קליפים|קטעים|reels?|clips?|videos?)"
    m = re.search(rf"(\d+)\s+(?:\S+\s+){{0,2}}?{unit}", t)
    words_n = {"שניים": 2, "שני": 2, "שתיים": 2, "שלושה": 3, "שלוש": 3, "ארבעה": 4, "ארבע": 4, "חמישה": 5, "חמש": 5, "שישה": 6, "שש": 6,
               "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
    tokens = re.findall(r"[\w\u0590-\u05FF]+", t)
    wm = next((words_n[x] for x in tokens if x in words_n and re.search(rf"\b{x}\s+(?:\S+\s+){{0,2}}?{unit}", t)), None)
    one = re.search(rf"{unit}\s+(?:אחד|אחת)\b|\b(?:one|a single)\s+{unit}", t)
    n = int(m.group(1)) if m else (wm or (1 if one else 3))
    if n > 6: notes.append(f"ביקשת {n}; התקרה בבדיקה היא 6"); n = 6
    style = next((sid for sid, ws in STYLE_WORDS if any(w in t for w in ws)), None)
    dur = re.search(r"(\d+)\s*[-–]\s*(\d+)\s*(?:שניות|sec|s\b)", t)
    lo, hi = (int(dur.group(1)), int(dur.group(2))) if dur else (25, 55)
    if not text: notes.append("לא הגיעה הוראה; ברירת מחדל: 3 רילסים")
    return dict(n=n, style=style, min_s=max(12, lo), max_s=min(90, max(lo + 8, hi)), notes=notes, raw=text or "")

class Telegram:
    def __init__(self, token):
        self.base = f"{API}/bot{token}"; self.file_base = f"{API}/file/bot{token}"; self.c = httpx.Client(timeout=120)
    def call(self, method, **params):
        r = self.c.post(f"{self.base}/{method}", data=params); r.raise_for_status(); d = r.json()
        if not d.get("ok"): raise RuntimeError(f"{method}: {d}")
        return d["result"]
    def send(self, chat, text, reply_markup: dict | None = None):
        extra = dict(reply_markup=json.dumps(reply_markup)) if reply_markup else {}
        return self.call("sendMessage", chat_id=chat, text=text[:4000], **extra)
    def send_video(self, chat, path: Path, caption: str, reply_markup: dict | None = None):
        data = dict(chat_id=chat, caption=caption[:1000], supports_streaming="true")
        if reply_markup: data["reply_markup"] = json.dumps(reply_markup)
        with open(path, "rb") as f:
            r = self.c.post(f"{self.base}/sendVideo", data=data, files={"video": (path.name, f, "video/mp4")}, timeout=600)
        r.raise_for_status(); return r.json()
    def send_photo(self, chat, path: Path, caption: str = ""):
        with open(path, "rb") as f:
            r = self.c.post(f"{self.base}/sendPhoto", data=dict(chat_id=chat, caption=caption[:1000]), files={"photo": (path.name, f, "image/png")}, timeout=120)
        r.raise_for_status(); return r.json()
    def download(self, file_id, dest: Path):
        info = self.call("getFile", file_id=file_id)
        if os.path.isabs(info["file_path"]) and os.path.exists(info["file_path"]):  # local server returns a path on disk
            shutil.copyfile(info["file_path"], dest); return dest
        with self.c.stream("GET", f"{self.file_base}/{info['file_path']}") as r, open(dest, "wb") as f:
            r.raise_for_status()
            for chunk in r.iter_bytes(1 << 20): f.write(chunk)
        return dest

PLAN_TIMEOUT_S = int(os.environ.get("WA_PLAN_TIMEOUT_S", "1800"))
MAX_PLAN_ROUNDS = 4
APPROVALS: dict[str, "queue.Queue"] = {}   # job name -> decisions from the owner (filled by the main polling thread)

def plan_keyboard(job: str) -> dict:
    return {"inline_keyboard": [[{"text": "✅ מאשר, תרנדר", "callback_data": f"p|{job}|ok"},
                                 {"text": "✏️ לשנות", "callback_data": f"p|{job}|edit"}]]}

def ask_plan(tg, chat: int, job: str, plan: str) -> tuple[str, str | None]:
    """Send the plan and block this worker until the owner approves, asks for a change, or the timeout passes."""
    q = APPROVALS.setdefault(job, queue.Queue())
    tg.send(chat, plan + "\n\nלאשר, או לשנות משהו?", reply_markup=plan_keyboard(job))
    try:
        return q.get(timeout=PLAN_TIMEOUT_S)
    except queue.Empty:
        return "timeout", None
    finally:
        APPROVALS.pop(job, None)

def rating_keyboard(key: str, chosen: int | None = None) -> dict:
    """Inline 1-5 buttons under a reel. callback_data 'r|<job>/<reelN>|<n>' stays well under Telegram's 64 bytes."""
    return {"inline_keyboard": [[{"text": (f"✓{n}" if n == chosen else str(n)), "callback_data": f"r|{key}|{n}"} for n in range(1, 6)]]}

def drive_direct(url: str) -> str:
    m = re.search(r"drive\.google\.com/(?:file/d/|open\?id=)([\w-]+)", url)
    return f"https://drive.usercontent.google.com/download?id={m.group(1)}&export=download&confirm=t" if m else url

class Metrics:
    """Samples CPU and memory of this process tree (bot + ffmpeg/node/chrome children) while a job runs."""
    def __init__(self):
        import psutil
        self.p = psutil.Process(); self.peak_rss = 0; self.cpu = []; self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()
    def _run(self):
        import psutil
        while not self._stop.is_set():
            try:
                procs = [self.p] + self.p.children(recursive=True)
                self.peak_rss = max(self.peak_rss, sum(x.memory_info().rss for x in procs if x.is_running()))
                self.cpu.append(psutil.cpu_percent(interval=None))
            except Exception:
                pass
            time.sleep(2)
    def stop(self):
        self._stop.set(); c = [x for x in self.cpu if x > 0]
        return dict(peak_rss_mb=round(self.peak_rss / 2**20), mean_cpu_pct=round(sum(c) / len(c), 1) if c else None, machine_cpus=os.cpu_count())

def envelope(path, s, e, fps=10):
    import numpy as np, soundfile as sf, tempfile
    wav = tempfile.mktemp(suffix=".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(s), "-to", str(e), "-i", str(path), "-ac", "1", "-ar", "8000", wav], check=True)
    y, sr = sf.read(wav); os.remove(wav); hop = sr // fps
    rms = np.array([np.sqrt((y[i:i + hop] ** 2).mean()) for i in range(0, max(0, len(y) - hop), hop)]) if len(y) > hop else np.zeros(1)
    env = np.clip(rms / (np.percentile(rms, 95) + 1e-9), 0, 1)
    return np.convolve(env, np.ones(3) / 3, mode="same").round(3).tolist()

_LID = {}
def detect_language(path) -> tuple[str, float]:
    from faster_whisper import WhisperModel, decode_audio
    m = _LID.get("m") or _LID.setdefault("m", WhisperModel("large-v3-turbo", device="cpu", compute_type="int8"))  # load once per bot run
    audio = decode_audio(str(path), sampling_rate=16000)
    mid = len(audio) // 2; clip = audio[max(0, mid - 16000 * 15): mid + 16000 * 15]
    lang, p, _ = m.detect_language(clip)
    return lang, round(float(p), 3)

def run_job(tg: Telegram, chat: int, job_dir: Path, src: Path, req: dict):
    from editor.index.build import build as build_index, probe
    from editor.podcast.moments_heuristic import mine
    from editor.reel.build import build, build_audio
    from editor.artdirect import slop
    from editor.podcast.run import master
    from editor.reel import qa
    from editor.reel.tighten import pace_for
    log = dict(request=req, stages={}, failures=[], cost_usd=0.0, paid_calls=0, src=src.name, started=time.strftime("%Y-%m-%d %H:%M:%S"))
    save = lambda: (job_dir / "job.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    met = Metrics(); T0 = time.time()
    def stage(name, fn):
        t = time.time()
        try:
            out = fn(); log["stages"][name] = dict(seconds=round(time.time() - t, 1), ok=True); save(); return out
        except Exception as e:
            log["stages"][name] = dict(seconds=round(time.time() - t, 1), ok=False, error=f"{type(e).__name__}: {e}"[:400])
            log["failures"].append(dict(stage=name, error=str(e)[:400], trace=traceback.format_exc()[-1500:])); save(); raise
    try:
        pr = stage("probe", lambda: probe(str(src)))
        mins = pr["duration"] / 60; audio_only = pr.get("audio_only", False)
        from editor.bot import studio_route
        rt = studio_route.route(req.get("raw", ""), pr); log["route"] = rt
        def register(key, msg_id, tl, mode, lang=None):
            fb.register_sent(key, msg_id, style=f"studio-{mode}", hook="", first="", s=0.0, e=float(tl.get("duration", 0)), lang=lang or "he",
                             brain="מנוע הסטודיו", why=None, src=src.name, request=req.get("raw", "")[:300])
        def studio_summary():
            log.update(total_seconds=round(time.time() - T0, 1), resources=met.stop()); save()
            st = log["stages"]; sec = lambda k: st.get(k, {}).get("seconds", 0) / 60
            tg.send(chat, "סיכום:\n"
                    f"• זמן כולל: {log['total_seconds'] / 60:.1f} דקות"
                    + (f"\n• תמלול: {sec('index'):.1f} דקות" if "index" in st else "")
                    + (f"\n• הפרדה מהרקע: {sec('studio.separate'):.1f} דקות" if "studio.separate" in st else "")
                    + f"\n• עריכה, בדיקה ורינדור: {sec('studio.edit'):.1f} דקות"
                    f"\n• זיכרון שיא: {log['resources']['peak_rss_mb']} MB\n• עלות: $0\n• תקלות: {len(log['failures'])}\n\n"
                    "דרג את הריל בכפתורים שמתחתיו וכתוב הערה. זה נשמר ומשפיע על הבאים.")
        if rt == "fashion":
            tg.send(chat, f"קיבלתי וידאו של {pr['duration']:.0f} שניות.")
            studio_route.run(tg, chat, job_dir, src, "fashion", stage, log, None, SEND_LIMIT, rating_keyboard, register)
            studio_summary(); return
        tg.send(chat, f"קיבלתי: {'שמע' if audio_only else 'וידאו'} באורך {mins:.0f} דקות. מזהה שפה…")
        lang, lp = stage("language", lambda: detect_language(src))
        log["language"] = dict(code=lang, p=lp)
        eta = mins * (0.55 if lang == "he" else 0.4) + (0 if audio_only else mins * 0.25)
        tg.send(chat, f"שפה: {lang} (ביטחון {lp}). מתמלל ומנתח. הערכת זמן לניתוח: כ-{eta:.0f} דקות על השרת הזה (מעבד בלבד).")
        idx_path = job_dir / "index.json"
        idx = stage("index", lambda: build_index(str(src), lang, str(idx_path)))
        log["asr"] = dict(words=len(idx["asr"]["words"]), mean_word_p=idx["asr"]["mean_word_p"], model=idx["asr"]["model"])
        if rt == "decide":
            wpm = studio_route.speech_wpm(idx); log["speech_wpm"] = round(wpm, 1)
            rt = "fashion" if wpm < studio_route.SPEECH_WPM else "talking"; log["route"] = rt
        if rt == "talking" and lang != "he":
            tg.send(chat, "מצב הסטודיו לדיבור תומך כרגע רק בעברית, אז אני עורך במסלול הרגיל."); rt = "podcast"; log["route"] = rt
        if rt in ("talking", "fashion"):
            studio_route.run(tg, chat, job_dir, src, rt, stage, log, idx_path, SEND_LIMIT, rating_keyboard,
                             lambda k, m, tl, mode: register(k, m, tl, mode, lang))
            studio_summary(); return
        brain = "כללים, בלי מודל שפה"; summary = ""
        def pick():
            nonlocal brain, summary
            if os.environ.get("ANTHROPIC_API_KEY"):
                from editor.podcast import moments_llm
                from editor.feedback import rules
                from editor.bot.understand import request_for_prompt
                model = os.environ.get("WA_LLM_MODEL", "claude-sonnet-5-5"); cap = float(os.environ.get("WA_LLM_CAP_USD", "100"))
                taste = "\n\n".join(x for x in (rules.as_prompt(), fb.as_prompt()) if x)
                log["feedback_in_prompt"] = dict(rules=len(rules.load()["rules"]), reels=fb.as_prompt().count("\n- "))
                try:
                    r = moments_llm.mine(idx, lang, model, cap, n=req["n"], min_s=req["min_s"], max_s=req["max_s"], label="bot-moments",
                                         feedback=taste, request=request_for_prompt(req))
                    log["cost_usd"] += r["meta"].get("cost_usd") or 0; log["paid_calls"] += 1; log["llm"] = dict(model=model, returned=r["returned"], valid=r["valid"], summary=r["summary"])
                    out = [dict(m, score=m["standalone"] + m["payoff"]) for m in r["moments"]][:req["n"]]
                    if out:
                        brain = f"Claude ({model}), עלות ${log['cost_usd']:.3f}"; summary = r["summary"]; return out
                    log["failures"].append(dict(stage="moments.llm", error="no valid moments returned"))
                except Exception as e:
                    log["failures"].append(dict(stage="moments.llm", error=f"{type(e).__name__}: {e}"[:400]))
                brain = "כללים (Claude נכשל, ראה דוח)"
            return mine(idx, lang, n=req["n"], min_s=req["min_s"], max_s=req["max_s"])
        smart = bool(os.environ.get("ANTHROPIC_API_KEY"))
        for rnd in range(MAX_PLAN_ROUNDS if smart else 1):
            moments = stage("moments" if rnd == 0 else f"moments.round{rnd + 1}", pick)
            log["moments"] = [dict(s=m["s"], e=m["e"], score=m["score"], first=m["hook_text"][:120], why=m.get("why")) for m in moments]; save()
            if not moments:
                tg.send(chat, "לא מצאתי קטעים מתאימים באורך שביקשת. נכשל בשלב בחירת הקטעים."); return
            lst = "\n".join(f"{i + 1}. {time.strftime('%M:%S', time.gmtime(m['s']))}-{time.strftime('%M:%S', time.gmtime(m['e']))} "
                            f"({m['e'] - m['s']:.0f} שנ'): «{m['hook_text'][:80]}»" + (f"\n   למה: {m['why']}" if m.get("why") else "")
                            for i, m in enumerate(moments))
            learned = None if req["style"] else fb.best_style()
            style = req["style"] or learned or ("editorial-clean" if audio_only else "cinematic")
            why_style = "" if req["style"] else (" (הכי אהבת אותו עד עכשיו לפי הציונים)" if learned else " (ברירת מחדל)")
            log["style"] = dict(id=style, source="request" if req["style"] else ("feedback" if learned else "default"))
            plan = (f"על מה הפרק: {summary}\n\n" if summary else "") + f"התוכנית ({brain}):\n{lst}\n\nסגנון: {style}{why_style}."
            if not smart:
                tg.send(chat, plan + " מתחיל לרנדר."); break
            decision, change = ask_plan(tg, chat, job_dir.name, plan)
            log.setdefault("plan_rounds", []).append(dict(decision=decision, change=change)); save()
            if decision == "ok":
                tg.send(chat, "מעולה, מתחיל לרנדר."); break
            if decision == "timeout":
                tg.send(chat, f"לא קיבלתי תשובה {PLAN_TIMEOUT_S // 60} דקות, אז ממשיך עם התוכנית הזאת."); break
            if rnd == MAX_PLAN_ROUNDS - 1:
                tg.send(chat, "זה היה הסבב האחרון לשינויים בעבודה הזאת. מרנדר את התוכנית האחרונה."); break
            from editor.bot.understand import understand
            u = understand(change); req = dict(req, change=change, style=u.get("style") or req["style"])
            tg.send(chat, "מעדכן את התוכנית לפי מה שביקשת…")
        pub = job_dir / "public"; pub.mkdir(exist_ok=True)
        if not (pub / src.name).exists(): os.link(src, pub / src.name)
        for k, m in enumerate(moments):
            d = job_dir / f"reel{k + 1}"; d.mkdir(exist_ok=True)
            try:
                def make():
                    if audio_only:
                        return build_audio(idx, m, src.name, lang, style, envelope=envelope(src, m["s"], m["e"]), src_path=str(src))
                    return build(idx, m, src.name, lang, style, src_path=str(src))
                tl = stage(f"reel{k + 1}.timeline", make)
                def sound():   # effects on on-screen events, by the owner's sound rules; never fatal
                    if os.environ.get("WA_SFX", "1") == "0": return []
                    try:
                        from editor.sound import sfx
                        ev = sfx.plan(tl, sfx.voice_level(str(src), m["s"], m["e"]), seed=f"{job_dir.name}/{k}")
                        tl["sfx"] = sfx.materialize(ev, pub, prefix=f"reel{k + 1}_")
                        return [dict(kind=x["kind"], title=x["title"], s=x["s"], gain_db=x["gain_db"]) for x in tl["sfx"]]
                    except Exception as e:
                        tl.pop("sfx", None); return [dict(error=f"{type(e).__name__}: {e}"[:200])]
                log.setdefault("sound", {})[f"reel{k + 1}"] = stage(f"reel{k + 1}.sound", sound)
                (d / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False), encoding="utf-8")
                v = slop.check(tl)
                def render():
                    r = subprocess.run(["node", "scripts/render.mjs", str(d / "timeline.json"), str(d / "raw.mp4"), str(pub)], cwd=ROOT / "render",
                                       capture_output=True, text=True, env=dict(os.environ, RENDER_CONCURRENCY=str(os.cpu_count() or 2)))
                    if r.returncode: raise RuntimeError((r.stderr or r.stdout)[-600:])
                stage(f"reel{k + 1}.render", render)
                stage(f"reel{k + 1}.master", lambda: (master(d / "raw.mp4", d / "reel.mp4"), (d / "raw.mp4").unlink()))
                out = d / "reel.mp4"
                def check():   # a bug in a check must never cost the owner the reel itself
                    try: return qa.timeline(tl) + qa.video(out, tl, pace_for(tl["tokens"]))
                    except Exception as e: return [dict(rule="qa-error", severity="warn", detail=f"{type(e).__name__}: {e}"[:200])]
                issues = stage(f"reel{k + 1}.qa", check)
                log.setdefault("qa", {})[f"reel{k + 1}"] = dict(issues=issues, edit=tl.get("edit")); save()
                if out.stat().st_size > SEND_LIMIT:
                    raise RuntimeError(f"file {out.stat().st_size // 2**20} MB exceeds Telegram's 50 MB bot upload limit")
                ed = tl.get("edit") or {}
                tight = f"\nקיצצתי {ed['saved_s']:.1f} שניות של שתיקות ({ed['cuts']} חיתוכים)" if ed.get("cuts") else ""
                if tl.get("sfx"): tight += f"\nאפקטי סאונד: {len(tl['sfx'])} (" + ", ".join(sorted({dict(intro="פתיחה", title="כותרת", layout="מעבר", punch="זום").get(x['kind'], x['kind']) for x in tl['sfx']})) + ")"
                cap = (f"ריל {k + 1}/{len(moments)} · {tl['duration']:.0f} שניות · מקור {time.strftime('%M:%S', time.gmtime(m['s']))}" + tight
                       + f"\n{qa.he(issues)}" + (f"\nאזהרות עיצוב: {', '.join(x['rule'] for x in v)}" if v else ""))
                key = f"{job_dir.name}/reel{k + 1}"
                sent = stage(f"reel{k + 1}.send", lambda: tg.send_video(chat, out, cap + "\nאיך יצא? דרג 1-5:", reply_markup=rating_keyboard(key)))
                fb.register_sent(key, (sent.get("result") or {}).get("message_id"), style=style, hook=m.get("hook_text", "")[:200],
                                 first=m.get("first_sentence_text", m.get("hook_text", ""))[:200], s=m["s"], e=m["e"], lang=lang,
                                 brain=brain, why=m.get("why"), src=src.name, request=req.get("raw", "")[:300])
            except Exception as e:
                tg.send(chat, f"ריל {k + 1} נכשל: {str(e)[:300]}")
        log.update(total_seconds=round(time.time() - T0, 1), resources=met.stop()); save()
        st = log["stages"]; rs = [v["seconds"] for k, v in st.items() if k.endswith(".render")]
        tg.send(chat, "סיכום בדיקה:\n"
                f"• זמן כולל: {log['total_seconds'] / 60:.1f} דקות\n• ניתוח: {st.get('index', {}).get('seconds', 0) / 60:.1f} דקות\n"
                f"• רינדור: {', '.join(f'{x / 60:.1f}' for x in rs)} דקות לריל\n• זיכרון שיא: {log['resources']['peak_rss_mb']} MB, מעבד ממוצע {log['resources']['mean_cpu_pct']}%\n"
                + (f"• עלות Claude: ${log['cost_usd']:.3f} ({log['paid_calls']} קריאות)\n" if log["paid_calls"] else "• עלות: $0 (אין קריאות בתשלום)\n") + f"• תקלות: {len(log['failures'])}\n\n"
                "דרג כל ריל בכפתורים שמתחתיו. אחרי הדירוג אפשר לכתוב הערה חופשית (מה לשנות). כל זה נשמר ומשפיע על הרילים הבאים.")
    except Exception as e:
        log.update(total_seconds=round(time.time() - T0, 1), resources=met.stop()); save()
        tg.send(chat, f"העבודה נכשלה בשלב {list(log['stages'])[-1] if log['stages'] else 'התחלה'}: {str(e)[:300]}")

def main():
    if not TOKEN:
        raise SystemExit("WA_TEST_BOT_TOKEN is not set")
    tg = Telegram(TOKEN); DATA.mkdir(parents=True, exist_ok=True)
    me = tg.call("getMe"); print("test bot running as @" + me.get("username", "?"), flush=True)
    jobs: "queue.Queue" = queue.Queue(); pending = {}
    def worker():
        while True:
            chat, job_dir, src, req = jobs.get()
            try: run_job(tg, chat, job_dir, src, req)
            except Exception: traceback.print_exc()
    threading.Thread(target=worker, daemon=True).start()
    offset = 0; awaiting = {}   # chat -> reel key whose comment we are waiting for (set after a rating tap)
    while True:
        try:
            ups = tg.call("getUpdates", offset=offset, timeout=50, allowed_updates='["message","callback_query"]')
        except Exception as e:
            print("poll error", str(e)[:200], flush=True); time.sleep(5); continue
        for u in ups:
            offset = u["update_id"] + 1
            try:
                handle_update(tg, u, jobs, pending, awaiting)
            except Exception:
                traceback.print_exc()

def handle_feedback(tg: Telegram, u: dict, awaiting: dict) -> bool:
    """Rating taps, comments and text replies to a reel. Returns True when the update was feedback (consumed)."""
    cq = u.get("callback_query")
    if cq:
        if cq.get("from", {}).get("id") != OWNER:
            return True
        parts = (cq.get("data") or "").split("|"); chat = cq["message"]["chat"]["id"]
        if len(parts) == 3 and parts[0] == "u":   # publishing assistant buttons (editor.publish.flow)
            from editor.publish import flow
            flow.on_callback(tg, cq, parts[1], parts[2]); return True
        if len(parts) == 3 and parts[0] == "p":   # plan approval buttons
            job, what = parts[1], parts[2]
            if job not in APPROVALS:
                tg.call("answerCallbackQuery", callback_query_id=cq["id"], text="התוכנית הזאת כבר לא פעילה"); return True
            tg.call("answerCallbackQuery", callback_query_id=cq["id"])
            if what == "ok":
                PLAN_EDIT.pop(chat, None); APPROVALS[job].put(("ok", None))
            else:
                PLAN_EDIT[chat] = job; tg.send(chat, "מה לשנות? כתוב במילים שלך (למשל: 'בלי הקטע השני, תחפש משהו מצחיק יותר').")
            return True
        if len(parts) == 2 and parts[0] == "x" and parts[1].isdigit():   # delete a learned rule
            from editor.feedback import rules
            gone = rules.delete(int(parts[1]))
            tg.call("answerCallbackQuery", callback_query_id=cq["id"], text="נמחק" if gone else "לא נמצא")
            if gone:
                tg.send(chat, f"מחקתי את הכלל: {gone}\n\n" + rules.summary_he(), reply_markup=rules_keyboard())
            return True
        if len(parts) == 3 and parts[0] == "r" and parts[2].isdigit():
            key, n = parts[1], int(parts[2]); chat = cq["message"]["chat"]["id"]
            fb.add_rating(key, n); awaiting[chat] = key
            tg.call("answerCallbackQuery", callback_query_id=cq["id"], text=f"נשמר: {n}/5")
            try:
                tg.call("editMessageReplyMarkup", chat_id=chat, message_id=cq["message"]["message_id"], reply_markup=json.dumps(rating_keyboard(key, n)))
            except Exception:
                pass  # cosmetic only
            tg.send(chat, f"קיבלתי {n}/5. מה לשנות או מה אהבת? כתוב הערה חופשית (או 'דלג').")
        else:
            tg.call("answerCallbackQuery", callback_query_id=cq["id"])
        return True
    msg = u.get("message") or {}
    chat = msg.get("chat", {}).get("id"); text = (msg.get("text") or "").strip()
    if msg.get("from", {}).get("id") != OWNER or not text or text.startswith("/") or msg.get("audio") or msg.get("video") or msg.get("voice") or msg.get("document"):
        return False
    from editor.publish import flow
    if flow.on_text(tg, msg):   # caption for a waiting video, a new caption, or "כותרת: ..."
        return True
    reply_to = (msg.get("reply_to_message") or {}).get("message_id")
    key = fb.key_for_message(reply_to) if reply_to else None
    if key:  # a text reply to a reel: optional leading rating, the rest is a comment
        m = re.match(r"^\s*([1-5])(?:\s*/\s*5)?\b[\s.,:-]*(.*)$", text, re.S)
        if m: fb.add_rating(key, int(m.group(1))); text = m.group(2).strip()
        fb.add_comment(key, text); awaiting.pop(chat, None)
        tg.send(chat, "נשמר. זה ישפיע על הרילים הבאים."); learn_async(tg, chat); return True
    if chat in PLAN_EDIT and not re.search(r"https?://", text):   # the owner's change request for a pending plan
        job = PLAN_EDIT.pop(chat)
        if job in APPROVALS:
            APPROVALS[job].put(("edit", text)); return True
    if chat in awaiting and not re.search(r"https?://", text):
        key = awaiting.pop(chat)
        if text in ("דלג", "skip", "-"):
            tg.send(chat, "בסדר, בלי הערה."); return True
        fb.add_comment(key, text)
        tg.send(chat, "נשמר. זה ישפיע על הרילים הבאים."); learn_async(tg, chat); return True
    return False

PLAN_EDIT: dict[int, str] = {}   # chat -> job whose plan the owner is about to change (after tapping "לשנות")

def rules_keyboard() -> dict | None:
    from editor.feedback import rules
    n = len(rules.load()["rules"])
    if not n:
        return None
    btn = [{"text": f"🗑 {i}", "callback_data": f"x|{i}"} for i in range(1, n + 1)]
    return {"inline_keyboard": [btn[i:i + 6] for i in range(0, n, 6)]}

def learn_async(tg: Telegram, chat: int):
    """After a new comment: let Claude rewrite the standing rules in the background (never blocks the bot)."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return
    def run():
        from editor.feedback import rules
        try:
            before = [r["rule_he"] for r in rules.load()["rules"]]
            after = [r["rule_he"] for r in rules.distill()["rules"]]
            new = [r for r in after if r not in before]
            if new:
                tg.send(chat, "למדתי מההערה שלך:\n" + "\n".join(f"• {r}" for r in new[:3]) + "\n\nכל הכללים: /feedback")
        except Exception:
            traceback.print_exc()
    threading.Thread(target=run, daemon=True).start()

def handle_update(tg: Telegram, u: dict, jobs, pending: dict, awaiting: dict):
    if handle_feedback(tg, u, awaiting):
        return
    msg = u.get("message") or {}
    chat = msg.get("chat", {}).get("id"); user = msg.get("from", {}).get("id")
    if user != OWNER:
        return  # owner only, silently
    text = msg.get("text") or msg.get("caption") or ""
    if text.strip() in ("/start", "/help"):
        from editor.publish import flow
        if flow.enabled():
            tg.send(chat, "שלח סרטון עם הכיתוב שלו, ואני אכין פרסום לאינסטגרם, יוטיוב וטיקטוק. "
                          "תקבל תצוגה מקדימה עם כפתורים, ושום דבר לא עולה לפני שתלחץ 'לפרסם'.\n"
                          "רוצה עריכה במקום פרסום? כתוב 'תערוך' בכיתוב של הסרטון.")
        tg.send(chat, "בוט בדיקות של המנוע החדש.\n"
                      "• קליפ קצר (עד 3 דקות) של מישהו שמדבר למצלמה: אערוך אותו כריל אחד בסטודיו - טקסט שזז סביבך, מוזיקה, אפקטים ובדיקת איכות.\n"
                      "• קליפ ויזואלי בלי דיבור (או כתוב 'אופנה'): חיתוכים על הביט, בלי טקסט.\n"
                      "• פודקאסט (שמע או וידאו ארוך, או כתוב 'פודקאסט') עם הוראה חופשית, למשל: 'תוציא 3 רילסים ויראליים'. "
                      "קבצים עד 20MB עוברים ישירות; לקובץ גדול יותר שלח קישור הורדה (למשל מגוגל דרייב, משותף לכל מי שיש לו קישור).\n"
                      "לפני הרינדור אשלח לך תוכנית עם כפתורים: לאשר או לשנות.\n"
                      "אחרי כל ריל: דרג 1-5 בכפתורים וכתוב הערה. /feedback מראה מה למדתי עד עכשיו. אפשר גם סתם לשאול אותי שאלה."); return
    if text.strip() == "/feedback":
        from editor.feedback import rules
        kb = rules_keyboard()
        tg.send(chat, fb.summary() + "\n\n" + rules.summary_he() + ("\n\nכלל שלא מתאים לך? לחץ על המספר שלו כדי למחוק." if kb else ""), reply_markup=kb); return
    media = msg.get("audio") or msg.get("voice") or msg.get("video") or msg.get("document")
    url = re.search(r"https?://\S+", text)
    job_dir = DATA / "jobs" / time.strftime("%Y%m%d-%H%M%S")
    if media or url:
        job_dir.mkdir(parents=True, exist_ok=True)
    if media:
        size = media.get("file_size", 0)
        if size > CLOUD_GETFILE_LIMIT:
            if text.strip(): pending[chat] = understand(text)
            tg.send(chat, f"הקובץ שוקל {size / 2**20:.0f}MB. טלגרם מאפשרת לבוט להוריד עד 20MB בלבד (במצב בדיקה בלי שרת Bot API מקומי). "
                          "אפשרויות: לשלוח קישור הורדה, או לשלוח את השמע דחוס (למשל MP3 ב-32kbps), שעה = כ-14MB."); return
        name = media.get("file_name") or ("audio.ogg" if msg.get("voice") else "input.bin")
        src = job_dir / ("source" + (Path(name).suffix or ".bin"))
        t = time.time(); tg.download(media["file_id"], src)
        from editor.publish import flow
        if flow.enabled() and flow.is_video_message(msg) and not flow.wants_edit(text):   # publishing assistant
            threading.Thread(target=flow.start, args=(tg, chat, job_dir, src, text), daemon=True).start(); return
        req = understand(text) if text.strip() else (pending.pop(chat, None) or understand(""))
    elif url:
        src = job_dir / "source.bin"; t = time.time()
        try:
            with httpx.stream("GET", drive_direct(url.group(0)), follow_redirects=True, timeout=600) as r, open(src, "wb") as f:
                r.raise_for_status()
                for chunk in r.iter_bytes(1 << 20): f.write(chunk)
        except Exception as e:
            host = urllib.parse.urlparse(url.group(0)).hostname
            tg.send(chat, f"לא הצלחתי להוריד מהקישור מ-{host} ({str(e)[:160]}). בדוק שהקישור פתוח לכל מי שיש לו קישור."); return
        rest = text.replace(url.group(0), " ").strip()
        req = understand(rest) if rest else (pending.pop(chat, None) or understand(""))
    else:
        u = understand(text)
        if u.get("intent") == "question" and u.get("reply_he"):
            tg.send(chat, u["reply_he"]); return
        pending[chat] = u
        tg.send(chat, (u.get("reply_he") or "קיבלתי את ההוראה.") + "\nעכשיו שלח את הפודקאסט (קובץ או קישור)."); return
    (job_dir / "download.json").write_text(json.dumps(dict(seconds=round(time.time() - t, 1), bytes=src.stat().st_size)), encoding="utf-8")
    notes = ("\n" + "\n".join(req["notes"])) if req["notes"] else ""
    wish = "".join(f"\n{label}: {req[k]}" for k, label in (("focus", "מחפש"), ("avoid", "בלי")) if req.get(k))
    from editor.bot import studio_route
    vdur = (msg.get("video") or {}).get("duration")
    raw = req.get("raw", "")
    short_video = msg.get("video") and vdur and vdur <= studio_route.STUDIO_MAX_S and not studio_route._has(raw, studio_route.PODCAST_WORDS)
    if short_video or studio_route._has(raw, studio_route.FASHION_WORDS + studio_route.STUDIO_WORDS):
        tg.send(chat, "התחלתי. זה קליפ קצר, אז אערוך אותו כריל אחד במנוע הסטודיו (דיבור למצלמה, או ויזואלי אם אין דיבור).")   # no "3 reels" default note: studio makes one reel
    else:
        tg.send(chat, f"התחלתי. הבנתי: {'ריל אחד' if req['n'] == 1 else str(req['n']) + ' רילסים'}, {req['min_s']}-{req['max_s']} שניות, "
                      f"סגנון: {req['style'] or 'יבחר לפי התוכן'}.{wish}{notes}")
    jobs.put((chat, job_dir, src, req))

def understand(text: str) -> dict:
    from editor.bot.understand import understand as _u
    return _u(text)

if __name__ == "__main__":
    main()
