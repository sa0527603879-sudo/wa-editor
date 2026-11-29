"""General rule-based planner (no LLM, no per-video code): media profile + free-form instruction -> Timeline JSON.
Dynamic design system: style params are derived from the instruction + footage statistics, not fixed templates.
Usage: planner.py profile.json "instruction" out_timeline.json [asr.json] [seed]"""
import json, sys, random, re, subprocess, numpy as np, cv2
prof = json.load(open(sys.argv[1])); instr = sys.argv[2]; out = sys.argv[3]
asr = json.load(open(sys.argv[4])) if len(sys.argv) > 4 and sys.argv[4] != "-" else None
asr_note = "none"
if asr:  # quality gate: caption only when the transcript is trustworthy (mixed-language or unclear speech produced garbage in tests)
    mp = sum(w.get("p", 1) for w in asr)/max(len(asr), 1)
    if mp < 0.85: asr_note = f"rejected (mean word probability {mp:.2f} < 0.85): no captions"; asr = None
    else: asr_note = f"accepted (mean p {mp:.2f})"
seed = int(sys.argv[5]) if len(sys.argv) > 5 else 1
D = json.load(open(sys.argv[6])) if len(sys.argv) > 6 and sys.argv[6] != "-" else {}  # optional Claude director choices
rnd = random.Random(seed)
W, H, FPS = 720, 1280, 30; DUR = round(min(prof["duration"], 30), 2); media = "media/clip.mp4"
# ---- 1. understand free-form instruction (keyword intents, Hebrew + English) ----
I = instr.lower()
has = lambda *k: any(x in I for x in k)
energy = 0.5 + 0.3*has("אנרגט","קצב","מהיר","fast","energetic","punchy","dynamic","דינמ") - 0.3*has("רגוע","איטי","calm","slow","gentle","קולנוע","cinematic","אלגנט")
mood = "cinematic" if has("קולנוע","cinematic","דרמט") else "bold" if has("נועז","bold","viral","ויראל","טיקטוק","tiktok") else "clean"
want_captions = has("כתוביות","captions","subtitles") or (asr is not None)
want_music = has("מוזיקה","music","שיר") and not has("בלי מוזיקה","no music")
# ---- 2. design system from footage + intent ----
cap = cv2.VideoCapture(prof["clip"]); cap.set(cv2.CAP_PROP_POS_MSEC, prof["duration"]*400); ok, fr = cap.read()
accent = "#FFD23F"
if ok:
    hsv = cv2.cvtColor(cv2.resize(fr,(64,64)), cv2.COLOR_BGR2HSV).reshape(-1,3).astype(float)
    wgt = hsv[:,1]*hsv[:,2]; hue = float(np.average(hsv[:,0], weights=wgt+1e-6))*2  # dominant hue in degrees
    comp = (hue+180) % 360  # complementary accent for contrast with the footage
    import colorsys; r,g,b = colorsys.hsv_to_rgb(comp/360, 0.75 if mood!="cinematic" else 0.45, 1.0); accent = "#%02X%02X%02X"%(int(r*255),int(g*255),int(b*255))
design = dict(accent=accent, mood=mood, energy=round(energy,2), caption_size=62 if mood!="bold" else 74, weight=800 if mood!="cinematic" else 600, stroke=3 if mood!="cinematic" else 1)
# ---- 3. framing: face-aware or fit-with-blur ----
fs = prof["face"]["track"]; landscape = prof["orientation"] == "landscape"; face_ok = prof["face"]["ratio"] >= 0.3 and len(fs) >= 3
if face_ok:  # reject unstable detections (screen recordings, patterns): centre must be consistent over time and the face large enough
    sx = float(np.std([f["x"]+f["w"]/2 for f in fs])); sy = float(np.std([f["y"]+f["h"]/2 for f in fs])); mh = float(np.median([f["h"] for f in fs]))
    face_ok = sx < 0.12 and sy < 0.12 and mh > 0.12
cx = float(np.median([f["x"]+f["w"]/2 for f in fs])) if face_ok else 0.5; cy = float(np.median([f["y"]+f["h"]/2 for f in fs])) if face_ok else 0.5
fh = float(np.median([f["h"] for f in fs])) if face_ok else 0
use_fit = False # wide scene without a subject: show whole frame on a blurred copy, no destructive crop
focus = f"{cx*100:.0f}% {max(0, min(100, cy*100)):.0f}%"
# ---- 4. rhythm: cut points ----
natural = [c for c in prof["scene_cuts"] if 0.8 < c < DUR-0.8]
seg = 4.2 - 2.6*energy; bpm = prof.get("audio_tempo_bpm") or 0
beat = 60/bpm if 50 < bpm < 200 else None
cuts = [0.0]
while cuts[-1] < DUR - 1.0:
    nxt = cuts[-1] + seg*rnd.uniform(0.8, 1.25)
    snap = [c for c in natural if abs(c-nxt) < 0.9]
    if snap: nxt = snap[0]
    elif beat: nxt = round(nxt/beat)*beat
    if DUR - nxt < 1.0: nxt = DUR
    cuts.append(round(nxt, 2))
    if nxt >= DUR: break
if cuts[-1] < DUR: cuts.append(DUR)
# ---- 5. layers ----
L = []; O = []; A = []
moves = ["push", "pull", "drift"]; trans = ["flash", "wipe", "circle", "slash", "slats"] if energy > 0.45 else ["flash", "wipe", "circle"]
if mood == "cinematic": trans = ["circle", "wipe"]
bt = prof.get("burned_text", {}); burned = bt.get("bottom_edge", 0) > 0.04 and bt.get("bottom_wide_components", 0) >= 1.0  # burned-in subtitles/lower-thirds: a crop would cut them
def seg_has_face(a, b):  # per-segment decision from the face track
    n = max(1, int((b-a)/0.5)); k = sum(1 for f in fs if a-0.01 <= f["t"] < b) if face_ok else 0
    return k >= 0.5*n
for i in range(len(cuts)-1):
    a, b = cuts[i], cuts[i+1]; d = b-a; mv = moves[i % 3]
    fit = landscape and (burned or not seg_has_face(a, b))       # no subject in this segment: show whole frame on a blurred copy
    end = min(DUR, b + (0.8 if i < len(cuts)-2 else 0))  # overlap so masked reveals never open onto black
    z0 = 1.0 if fit else [1.0, 1.22, 1.1][i % 3]
    z1 = z0 + (0.1 if mv == "push" else -0.08 if mv == "pull" else 0.03); z0, z1 = max(1.0, z0), max(1.0, z1)
    if fit:
        h = W*prof["height"]/prof["width"]
        L.append(dict(type="video", start=a, end=end, src=media, srcStart=a, muted=True, scale=1.9, blur=[{"t":0,"v":26}], grade=dict(brightness=0.55)))
        doc = (not face_ok) and (bt.get("bottom_edge", 0) > 0.06 or bt.get("top_wide_components", 0) > 0.7) and not burned  # slide / screen recording: never crop text
        if doc:
            L.append(dict(type="shape", start=a, end=end, color=accent, px=0, py=round((H-h)/2)-8, w=W, h=4))
            L.append(dict(type="video", start=a, end=end, src=media, srcStart=a, muted=True, w=W, h=round(h), py=round((H-h)/2), focus="50% 50%",
                          scale=[{"t":0,"v":1.0},{"t":d,"v":1.0}]))
            L.append(dict(type="shape", start=a, end=end, color=accent, px=0, py=round((H+h)/2)+4, w=W, h=4))
            continue
        top = 110  # stacked layout: full frame on top (nothing cropped, so burned-in text stays whole) + zoomed content panel below
        pan = rnd.choice([-1, 1]) * 36
        L.append(dict(type="video", start=a, end=end, src=media, srcStart=a, muted=True, w=W, h=720, py=H-720-40, focus="50% 45%",
                      scale=[{"t":0,"v":1.55},{"t":d,"v":1.75,"ease":"linear"}], x=[{"t":0,"v":-pan},{"t":d,"v":pan,"ease":"linear"}]))
        L.append(dict(type="shape", start=a, end=end, color=accent, px=0, py=H-720-44, w=W, h=4))
        lay = dict(type="video", start=a, end=end, src=media, srcStart=a, muted=True, w=W, h=round(h), py=top, focus="50% 50%",
                   scale=[{"t":0,"v":1.0},{"t":d,"v":1.04,"ease":"linear"}])
    else:
        lay = dict(type="video", start=a, end=end, src=media, srcStart=a, muted=True, focus=focus, scale=[{"t":0,"v":z0},{"t":d,"v":z1,"ease":"linear"}])
    if i > 0:
        tr_ok = [x for x in trans if x in ("flash","circle")] if (face_ok and not fit) else trans  # never wipe/slash/slats across a face
        t = tr_ok[(i+seed) % len(tr_ok)]
        if t in ("wipe","circle","slash"): lay["mask"] = {"type": t, "p": [{"t":0,"v":0,"ease":"out"},{"t":min(0.45,d/2),"v":1}]}
        elif t == "slats": lay["mask"] = {"type":"slats","n":7,"p":[{"t":0,"v":0},{"t":0.4,"v":1}]}
    L.append(lay)
    if i > 0 and energy > 0.45:
        O.append(dict(type="color", color="#fff", start=a, end=a+0.22, opacity=[{"t":0,"v":0.7},{"t":0.22,"v":0,"ease":"out"}]))
# ---- 6. captions from a verified ASR only (never invented), placed below the face ----
if asr and burned: asr_note += "; captions skipped: burned-in subtitles already present"
if asr and want_captions and not burned:
    top = int((cy*H + fh*H*0.9) if face_ok else H*0.78); top = max(900, min(top+40, 1040))
    i = 0
    while i < len(asr):
        g = asr[i:i+3]; s = g[0]["s"]; e = (asr[i+3]["s"] if i+3 < len(asr) else g[-1]["e"]+0.3) - 0.02
        O.append(dict(type="text", start=round(s,2), end=round(min(e,DUR),2), text=" ".join(x["w"] for x in g), highlight=[x["w"] for j, x in enumerate(g) if (i+j) in set(D.get("highlight_idx", []))], hlColor=accent, size=design["caption_size"], top=top, weight=design["weight"], stroke=design["stroke"], stagger=0.07, wordDur=0.2, color="#FFFFFF"))
        i += 3
# ---- 6b. director choices (word-index based; text always comes from the verified ASR) ----
if asr and D:
    hold = D.get("hold_clean", [])
    for k in D.get("keywords", [])[:4]:
        if not (0 <= k.get("idx", -1) < len(asr)): continue
        w = asr[k["idx"]]; t0 = w["s"]
        if any(a0 <= t0 < a1 for a0, a1 in hold): continue
        O.append(dict(type="text", start=round(t0,2), end=round(min(k.get("until", t0+1.4), DUR),2), text=w["w"].strip(",.?!:;"), size=96, top=60, color=accent if k.get("role")=="accent" else "#FFFFFF", stagger=0, wordDur=0.25, stroke=4, weight=900))
    for ci in D.get("flash_cuts", []):
        if 1 <= ci < len(cuts)-1 and not any(o.get("type")=="color" and abs(o["start"]-cuts[ci])<0.05 for o in O):
            O.append(dict(type="color", color="#fff", start=cuts[ci], end=round(cuts[ci]+0.22,2), opacity=[{"t":0,"v":0.7},{"t":0.22,"v":0,"ease":"out"}]))
# ---- 7. grade from exposure + loudness normalisation ----
lum = prof["exposure"]["mean_luma"]; bright = float(np.clip(1.0 + (118-lum)/255*0.8, 0.85, 1.25))
grade = dict(brightness=round(bright,3), contrast=1.08 if mood != "cinematic" else 1.15, saturate=(1.0 if face_ok else 1.08) if mood != "cinematic" else 0.95, sepia=0.04, hue=0)
if prof.get("has_audio"):
    lufs = prof.get("loudness_lufs", -20); gain = float(np.clip(10**((-14-lufs)/20), 0.25, 4.0))
    A.append(dict(src=media, start=0, end=DUR, srcStart=0, volume=round(min(gain,4.0),3)))
if D.get("music", {}).get("use") and prof["duration"] >= 8:
    mv = float(D["music"].get("volume", 0.12)); A.append(dict(src="media/music.mp3", start=0, end=DUR, srcStart=0, volume=[{"t":0,"v":round(mv*2,3)},{"t":0.6,"v":mv},{"t":max(1,DUR-1.2),"v":mv},{"t":DUR,"v":0}]))
tl = dict(fps=FPS, width=W, height=H, duration=DUR, grade=grade, vignette=0.2 if mood != "clean" else 0.1, layers=L, overlays=O, audio=A, design=design,
          plan_notes=dict(director=D.get("rationale"), asr=asr_note, instruction=instr, energy=energy, mood=mood, framing="per-segment: face-focus cover or fit+blur", burned_text=burned, focus=focus, cuts=cuts, note="gain capped x4: very quiet sources stay quiet; check loudness"))
json.dump(tl, open(out, "w"), ensure_ascii=False)
print(out, "mood", mood, "energy", round(energy,2), "framing", tl["plan_notes"]["framing"], "cuts", len(cuts)-1, "accent", accent)
