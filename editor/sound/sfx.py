"""Sound effects for reels, by the owner's sound rules (Desktop/סרטון3D לערוץ רגטון/sound-kit/SOUND-RULES.md):
- the voice is always the clearest; an effect sits 3-6 dB under it, lower when it lands on a word;
- every effect needs a reason on screen: the hook title arriving, a layout change, a punch-in, the opening;
  never on captions, labels or plain jump cuts;
- no sound twice in a row (each role rotates through 3 variants); a riser/swell at most once per reel;
- the peak lands one frame after the picture;
- a sound must keep >= 10% of its energy in 500-8000 Hz or a phone speaker will not play it.

Library: the owner's local Mixkit folder (WA_SFX_DIR, default Desktop/עריכת סרטונים/SFX/Mixkit). Mixkit licence:
use in videos is allowed, redistributing the files is not, so files are never copied into git; the kit choice
(names + analysis) is cached in data/sound/kit.json and each placed sound is rendered into the job folder.

plan(tl, voice_db) -> tl["sfx"] events; materialize(tl, public_dir) writes the processed files."""
import csv, hashlib, json, os, subprocess
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "data" / "sound" / "kit.json"
DEFAULT_DIR = Path.home() / "Desktop" / "עריכת סרטונים" / "SFX" / "Mixkit"
BAD = {"sci-fi", "fairy", "magic", "horror", "scary", "cartoon", "funny", "game", "video-game", "monster", "ship", "flying", "choir",
       "water", "splash", "animals", "laser", "gun", "weapon", "explosion", "glass", "metal", "falling", "crash", "alarm", "bird"}
ROLES = {   # role -> (folders, words in title/tags that qualify, max seconds)
    "whoosh": (["01 Whoosh & Transitions"], ["swoosh", "whoosh", "woosh", "sweep"], 2.0),
    "hit": (["03 Impacts & Hits", "02 Risers & Cinematic"], ["impact", "hit", "boom", "drum"], 3.0),
    "swell": (["02 Risers & Cinematic", "17 Musical Elements"], ["swell", "riser", "rise"], 6.0),
}
# chosen by ear-proxy for speech edits (short, dry, audible on a phone); they come first, the search fills the rest
PREFER = {
    "whoosh": ["Fast small sweep transition", "Fast air sweep transition", "Short transition sweep", "Fast swipe zoom",
               "Cinematic whoosh fast transition", "Fast sweep transition"],
    "hit": ["Quick zoom impact", "Weak hit impact", "Slide hit", "Blow breaking the air"],
    "swell": ["Cinematic swell stark transition", "Angelic swell presentation", "Cinematic synth riser", "Cinematic trailer riser"],
}
# per intensity: which on-screen events get a sound, and how many effects per 10 s at most
RULES = {0: dict(title="whoosh", layout=None, punch=None, intro=None, per_10s=0.5),
         1: dict(title="whoosh", layout="whoosh", punch=None, intro=None, per_10s=0.8),
         2: dict(title="whoosh", layout="whoosh", punch=None, intro="swell", per_10s=1.0),
         3: dict(title="whoosh", layout="whoosh", punch="hit", intro=None, per_10s=2.2)}
VARIANTS = 3

def library_dir() -> Path | None:
    p = Path(os.environ.get("WA_SFX_DIR") or DEFAULT_DIR)
    return p if (p / "catalog.csv").exists() else None

def _secs(d: str) -> int:
    m, s = d.split(":"); return int(m) * 60 + int(s)

def analyze(path: Path) -> dict | None:
    """Peak time, active loudness and the share of energy a phone speaker can play (500-8000 Hz)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "22050", "-f", "f32le", "-"], capture_output=True).stdout
    y = np.frombuffer(raw, np.float32)
    if len(y) < 2205:
        return None
    hop = 220; n = len(y) // hop; rms = np.sqrt((y[: n * hop].reshape(n, hop) ** 2).mean(1) + 1e-12)
    db = 20 * np.log10(rms + 1e-9); act = db > db.max() - 20
    spec = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2; f = np.fft.rfftfreq(len(y), 1 / 22050)
    band = float(spec[(f >= 500) & (f <= 8000)].sum() / (spec.sum() + 1e-12)); low = float(spec[f < 150].sum() / (spec.sum() + 1e-12))
    return dict(peak_s=round(int(np.argmax(rms)) * hop / 22050, 3), active_db=round(float(db[act].mean()), 1), peak_db=round(float(db.max()), 1),
                dur=round(len(y) / 22050, 2), phone_band=round(band, 3), sub_bass=round(low, 3))

def kit(refresh=False) -> dict:
    """Candidates per role that pass the phone-speaker rule, analysed once and cached."""
    if KIT.exists() and not refresh:
        return json.loads(KIT.read_text(encoding="utf-8"))
    lib = library_dir(); out = dict(library=str(lib) if lib else None, roles={})
    if not lib:
        return out
    rows = list(csv.DictReader(open(lib / "catalog.csv", encoding="utf-8-sig")))
    for role, (folders, words, max_s) in ROLES.items():
        picks, pref = [], PREFER.get(role, [])
        for r in rows:
            tags = {t.strip() for t in r["tags"].split(",")}; text = (r["title"] + " " + r["tags"]).lower()
            if r["title"] not in pref:
                if r["folder"] not in folders or tags & BAD or not any(w in text for w in words) or _secs(r["duration"]) > max_s:
                    continue
                if role == "hit" and not ({"cinematic", "drum", "boom"} & tags or "deep" in text):
                    continue
            a = analyze(lib / r["folder"] / r["file"])
            if a and a["phone_band"] >= 0.10:
                picks.append(dict(id=r["id"], title=r["title"], file=f"{r['folder']}/{r['file']}", preferred=r["title"] in pref, **a))
        picks.sort(key=lambda p: (pref.index(p["title"]) if p["title"] in pref else 99, -p["phone_band"], p["dur"]))
        seen = set(); out["roles"][role] = [p for p in picks if not (p["title"] in seen or seen.add(p["title"]))][:12]
    KIT.parent.mkdir(parents=True, exist_ok=True); KIT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out

def rules_for(T: dict) -> dict:
    r = dict(RULES.get(T.get("intensity", 1), RULES[1])); r.update(T.get("sound") or {})
    return r

def _speech(tl) -> list:
    return [(w["s"], w["e"]) for c in tl.get("captions") or [] for w in c["words"]]

def plan(tl: dict, voice_db: float, seed: str = "") -> list[dict]:
    """Effects for the on-screen events of a timeline. voice_db: active voice level of the source (dBFS)."""
    K = kit(); R = rules_for(tl["tokens"])
    if not K.get("roles") or R.get("off"):
        return []
    dur, fps = tl["duration"], tl.get("fps", 30); events = []
    if R.get("intro") and any(f.get("type") == "intro" for f in tl.get("fx") or []):
        events.append(("intro", 0.0, R["intro"]))
    for t in tl.get("titles") or []:
        if R.get("title"): events.append(("title", t["s"] + 0.05, R["title"]))
    clips = sorted(tl.get("clips") or [], key=lambda c: c["at"])
    for a, b in zip(clips, clips[1:]):   # a real change of picture: a new layout, not a jump cut inside one shot
        if R.get("layout") and a.get("layout") != b.get("layout"):
            events.append(("layout", b["at"], R["layout"]))
    if R.get("punch"):
        for c in clips:
            for p in c.get("punch") or []:
                events.append(("punch", c["at"] + p["t"] + 0.12, R["punch"]))   # the zoom lands ~0.12 s after it starts
    events.sort(key=lambda e: e[1])
    budget = max(1, round(R["per_10s"] * dur / 10)); kept, last_t = [], -9
    for ev in events:   # keep the earliest events within the budget, at least 1.2 s apart
        if ev[1] - last_t >= 1.2 and len(kept) < budget and ev[1] < dur - 0.5:
            kept.append(ev); last_t = ev[1]
    rot = {}; h = int(hashlib.md5(seed.encode()).hexdigest(), 16); speech = _speech(tl); out = []; prev = None
    for kind, t, role in kept:
        cands = K["roles"].get(role) or []
        if not cands: continue
        pool = cands[: VARIANTS] if len(cands) >= VARIANTS else cands
        k = (rot.get(role, h % len(pool)) + 1) % len(pool); rot[role] = k
        snd = pool[k]
        if prev and snd["file"] == prev and len(pool) > 1: snd = pool[(k + 1) % len(pool)]; rot[role] = (k + 1) % len(pool)
        prev = snd["file"]
        land = t + 1 / fps                                            # the peak lands one frame after the picture
        start = land - snd["peak_s"]
        over_word = any(s < land + 0.3 and e > land - 0.1 for s, e in speech)
        gain = (voice_db - (8 if over_word else 4)) - snd["active_db"]  # under the voice; lower on a word
        if role == "swell" and any(o["role"] == "swell" for o in out): continue
        out.append(dict(kind=kind, role=role, file=snd["file"], title=snd["title"], t=round(max(0.0, start), 3),
                        skip=round(max(0.0, -start), 3), gain_db=round(max(-30.0, min(12.0, gain)), 1), over_word=over_word))
    return out

def materialize(events: list[dict], public_dir: Path, prefix: str = "") -> list[dict]:
    """Render each placed sound (gain, short fades) into the job's public folder; returns timeline entries."""
    lib = library_dir(); out = []
    if not lib:
        return out
    for i, ev in enumerate(events):
        name = f"{prefix}sfx{i + 1}.m4a"
        af = f"atrim=start={ev['skip']},asetpts=PTS-STARTPTS,volume={ev['gain_db']}dB,afade=t=in:d=0.01,areverse,afade=t=in:d=0.08,areverse"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(lib / ev["file"]), "-af", af, "-ac", "2", "-ar", "48000", "-c:a", "aac",
                        "-b:a", "160k", str(public_dir / name)], check=True)
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(public_dir / name)],
                                 capture_output=True, text=True).stdout or 0.5)
        out.append(dict(src=name, s=ev["t"], e=round(ev["t"] + d, 3), kind=ev["kind"], title=ev["title"], gain_db=ev["gain_db"]))
    return out

def voice_level(src_path: str, s: float, e: float) -> float:
    """Active voice level of the moment (dBFS, mean of the loud 60% of 10 ms frames)."""
    from editor.reel.tighten import energy
    db = energy(src_path, s, e)
    return round(float(np.mean(db[db > np.percentile(db, 40)])), 1) if len(db) > 10 else -20.0
