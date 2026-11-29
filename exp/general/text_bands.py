"""Adds burned-in text/graphics evidence to a media profile: per 0.5s edge-density of horizontal text-like structure in bottom and top bands.
Usage: text_bands.py clip.mp4 profile.json  (updates profile['text_bands'])"""
import sys, json, cv2, numpy as np
clip, pj = sys.argv[1], sys.argv[2]; P = json.load(open(pj))
cap = cv2.VideoCapture(clip); dur = P["duration"]; rows = []; t = 0.0
def score(band):
    e = cv2.Canny(band, 80, 200); k = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 3)); m = cv2.morphologyEx(e, cv2.MORPH_CLOSE, k)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    wide = sum(1 for i in range(1, n) if st[i,2] > band.shape[1]*0.12 and st[i,3] < band.shape[0]*0.7 and st[i,4] > 150)
    return float((e > 0).mean()), wide
while t < dur:
    cap.set(cv2.CAP_PROP_POS_MSEC, t*1000); ok, f = cap.read()
    if not ok: break
    g = cv2.cvtColor(cv2.resize(f, (640, int(640*f.shape[0]/f.shape[1]))), cv2.COLOR_BGR2GRAY); h = g.shape[0]
    b = score(g[int(h*.78):int(h*.97)]); tp = score(g[:int(h*.14)]); rows.append(dict(t=round(t,1), bottom=b, top=tp)); t += 0.5
P["text_bands"] = rows
bw = np.mean([r["bottom"][1] for r in rows]); tw = np.mean([r["top"][1] for r in rows])
P["burned_text"] = dict(bottom_wide_components=round(float(bw),2), top_wide_components=round(float(tw),2), bottom_edge=round(float(np.mean([r["bottom"][0] for r in rows])),3))
json.dump(P, open(pj, "w"), ensure_ascii=False, indent=1); print(clip, P["burned_text"])
