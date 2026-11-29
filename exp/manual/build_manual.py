"""HAND-authored Timeline v3 for tg-38 (no AI): proves the engine can render a human-style edit. Not the AI path."""
import json, sys
W, H, FPS, DUR = 720, 1280, 30, 18.6
asr = json.load(open(sys.argv[1])); out = sys.argv[2]
FACE_Y = lambda s: 192 * (s - 1)  # keep the face stationary on screen while scaling about the centre
def cam(a, b, s0, s1, x0=0, x1=0):  # virtual camera move over layer time
    return dict(scale=[{"t": 0, "v": s0}, {"t": b - a, "v": s1}], y=[{"t": 0, "v": FACE_Y(s0)}, {"t": b - a, "v": FACE_Y(s1)}],
                x=[{"t": 0, "v": x0}, {"t": b - a, "v": x1}])
def vid(a, b, src0=None, **kw):
    d = dict(type="video", src="media/raw.mp4", start=a, end=b, srcStart=a if src0 is None else src0, muted=True); d.update(kw); return d
L = []
# A: opening, star-mask reveal + slow push
L.append(vid(0, 3.9, **cam(0, 3.9, 1.0, 1.08), mask={"type": "star", "p": [{"t": 0, "v": 0, "ease": "out"}, {"t": 1.4, "v": 2.8}]}))
# B: punch-in with slash transition
L.append(vid(3.38, 7.5, **cam(3.38, 7.5, 1.18, 1.26), mask={"type": "slash", "p": [{"t": 0, "v": 0, "ease": "out"}, {"t": 0.4, "v": 1}]}))
# C: list moment: 2x2 collage (same footage, different instants), whip in
L.append(dict(type="collage", src="media/raw.mp4", start=8.34, end=12.0, srcStart=8.34, cols=2, rows=2, offsets=[0, -3.0, -6.0, -8.0], zooms=[1.25, 1.4, 1.3, 1.5],
              mirror=True, scale=[{"t": 0, "v": 1.18}, {"t": 0.35, "v": 1.0, "ease": "out"}], blur=[{"t": 0, "v": 14}, {"t": 0.3, "v": 0}]))
# talking head returns on the speech-aligned frame, wide push
L.append(vid(11.38, 15.0, **cam(11.38, 15.0, 1.0, 1.18), mask={"type": "circle", "p": [{"t": 0, "v": 0, "ease": "out"}, {"t": 0.6, "v": 1}]}))
L.append(vid(14.46, DUR, **cam(14.46, DUR, 1.22, 1.1), mask={"type": "slats", "n": 7, "p": [{"t": 0, "v": 0}, {"t": 0.4, "v": 1}]}))
# ---- overlays (above the grade): flashes, title, keyword pops, captions, brand ----
O = []
for t in (3.38, 8.34, 11.38, 14.46):
    O.append(dict(type="color", color="#fff", start=t, end=t + 0.25, opacity=[{"t": 0, "v": 0.85}, {"t": 0.25, "v": 0, "ease": "out"}]))
O.append(dict(type="text", start=0.35, end=3.3, text="עורך וידאו AI", size=90, top=120, stagger=0.18, highlight=["AI"], hlColor="#00E0FF", stroke=3))
pops = [("קאטים", 8.34, "#FFD400"), ("כתוביות", 9.08, "#00E0FF"), ("אפקטים", 9.84, "#FF4D8D"), ("אנימציות", 10.72, "#7CFF6B")]
for w, t, c in pops:
    O.append(dict(type="text", start=t, end=11.4, text=w, size=120, top=330 + 150 * pops.index((w, t, c)), color=c, stagger=0, wordDur=0.3, stroke=4))
# captions from ASR: 3-word groups, bottom, skipped while the keyword pops occupy the screen
words = asr; i = 0
while i < len(words):
    g = words[i:i + 3]; a, b = g[0]["s"], (words[i + 3]["s"] if i + 3 < len(words) else g[-1]["e"] + 0.3) - 0.02
    if not (8.2 <= a < 11.4):
        O.append(dict(type="text", start=a, end=min(b, DUR), text=" ".join(x["w"] for x in g), size=70, top=1010, stagger=0.07, wordDur=0.2, weight=700, stroke=2))
    i += 3
# persistent graphic layers: top label bar + bottom strip
O.append(dict(type="shape", start=0, end=DUR, color="rgba(0,0,0,.55)", px=0, py=0, w=W, h=70))
O.append(dict(type="text", start=0, end=DUR, text="ניסוי עריכה אוטומטית", size=34, top=14, weight=500, stagger=0, wordDur=0.01, color="#ddd", shadow=False))
O.append(dict(type="shape", start=0, end=DUR, color="rgba(255,212,0,.9)", px=0, py=H - 14, w=W, h=14))
T = dict(fps=FPS, width=W, height=H, duration=DUR, grade=dict(contrast=1.1, saturate=1.2, sepia=0.06, brightness=1.03), vignette=0.35, layers=L, overlays=O,
         audio=[dict(src="media/raw.mp4", start=0, end=DUR, srcStart=0, volume=1.0),
                dict(src="media/music.mp3", start=0, end=DUR, srcStart=0.0, volume=[{"t": 0, "v": 0.0}, {"t": 1.0, "v": 0.14}, {"t": DUR - 2, "v": 0.14}, {"t": DUR, "v": 0.0}]),
                dict(src="media/whoosh.mp3", start=3.3, end=4.6, volume=0.5), dict(src="media/whoosh.mp3", start=8.26, end=9.5, volume=0.5),
                dict(src="media/hit1.mp3", start=11.32, end=12.5, volume=0.35), dict(src="media/whoosh.mp3", start=14.4, end=15.6, volume=0.5)])
json.dump(T, open(out, "w"), ensure_ascii=False, indent=1)
print("layers", len(L), "overlays", len(O))
