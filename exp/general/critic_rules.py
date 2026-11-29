"""Rule-based critic on a RENDERED video (free, deterministic). Proposes typed fixes (not deletions).
Usage: critic_rules.py video.mp4 timeline.json out.json"""
import sys, json, re, subprocess, numpy as np, cv2, soundfile as sf, pyloudnorm as pl, tempfile, os
vid, tlp, out = sys.argv[1:4]; TL = json.load(open(tlp)); probs = []
sh = lambda *a: subprocess.run(a, capture_output=True, text=True)
# 1. black frames (not caused by intended fades)
r = sh("ffmpeg","-i",vid,"-vf","blackdetect=d=0.08:pix_th=0.12","-an","-f","null","-")
for s,e in re.findall(r"black_start:([\d.]+).*?black_end:([\d.]+)", r.stderr):
    probs.append(dict(type="black_frames", t0=float(s), t1=float(e), severity="high", fix="extend previous layer overlap or open mask earlier"))
# 2. loudness / clipping
wav = tempfile.mktemp(suffix=".wav"); sh("ffmpeg","-v","error","-y","-i",vid,"-ac","1","-ar","22050",wav)
try:
    y, sr = sf.read(wav); lufs = pl.Meter(sr).integrated_loudness(y); pk = 20*np.log10(np.abs(y).max()+1e-9)
    if lufs < -17: probs.append(dict(type="quiet", value=round(lufs,1), severity="med", fix="raise gain (capped) or add compression; source may be too quiet"))
    if lufs > -11 or pk > -0.5: probs.append(dict(type="loud_or_clipping", value=round(lufs,1), peak=round(pk,1), severity="high", fix="lower gain / limiter"))
except Exception as e: lufs = None
if os.path.exists(wav): os.remove(wav)
# 3. frame-content checks at 2 fps: subject cropped, low content area (small picture on blur), flat frames
cap = cv2.VideoCapture(vid); fps = cap.get(cv2.CAP_PROP_FPS); casc = cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
dur = TL["duration"]; t = 0; flat = []; small = []
while t < dur - 0.2:
    cap.set(cv2.CAP_PROP_POS_MSEC, t*1000); ok, f = cap.read()
    if not ok: break
    g = cv2.cvtColor(cv2.resize(f, (180, 320)), cv2.COLOR_BGR2GRAY)
    if g.std() < 6: flat.append(t)
    band = g[int(320*.35):int(320*.65)]; edge = cv2.Canny(g, 60, 150)
    rows = np.where((edge > 0).mean(axis=1) > 0.01)[0]
    if len(rows) and (rows.max()-rows.min()) < 320*0.45: small.append(t)
    t += 0.5
def group(ts):
    gs = []
    for x in ts:
        if gs and x - gs[-1][1] <= 0.6: gs[-1][1] = x
        else: gs.append([x, x])
    return gs
for a,b in group(flat): probs.append(dict(type="flat_frame", t0=a, t1=b+0.5, severity="med", fix="fill with motion/scale or crop to content"))
for a,b in group(small):
    if b-a >= 1.5: probs.append(dict(type="small_picture_on_canvas", t0=a, t1=b+0.5, severity="med", fix="zoom to content (safe crop) or stack with a graphic panel; avoid tiny picture over blur"))
json.dump(dict(video=vid, lufs=None if lufs is None else round(float(lufs),1), problems=probs), open(out,"w"), indent=1)
print(vid, "lufs", lufs and round(float(lufs),1), "problems:", [(p["type"], p.get("t0")) for p in probs])
