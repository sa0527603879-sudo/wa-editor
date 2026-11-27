"""Scene 'kinetic': palette-driven background with drifting shapes and icon beats synced to narration words.
Icons: bars (growth chart), star (burst), heart (pulse), arrow (up), clock. Pure Pillow."""
import math
from PIL import Image, ImageDraw
W, H, SS = 1080, 1920, 2
def _c(x, a=0.0, b=1.0): return max(a, min(b, x))
def _bk(t): t = _c(t); c = 1.9; return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2
def _lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
PAL = {"top": (20, 30, 70), "bot": (90, 40, 130), "a": (255, 214, 0), "b": (80, 220, 200), "ink": (255, 255, 255)}

def _icon(d, kind, cx, cy, s, p, pal, t):
    a, b = pal["a"], pal["b"]
    if kind == "bars":
        for i, h in enumerate((0.35, 0.6, 0.9)):
            hh = s * h * 2 * _c(p * 1.4 - i * 0.2)
            x = cx + (i - 1) * s * 0.75
            d.rounded_rectangle([x - s * 0.28, cy + s - hh, x + s * 0.28, cy + s], s * 0.08, fill=a if i == 2 else b)
    elif kind == "star":
        pts = []
        for k in range(10):
            r = s if k % 2 == 0 else s * 0.45
            ang = -math.pi / 2 + k * math.pi / 5 + t * 0.8
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        d.polygon(pts, fill=a)
    elif kind == "heart":
        k = 1 + 0.08 * math.sin(t * 8)
        r = s * 0.5 * k
        d.ellipse([cx - r * 1.9, cy - r * 1.4, cx, cy + r * 0.6], fill=a); d.ellipse([cx, cy - r * 1.4, cx + r * 1.9, cy + r * 0.6], fill=a)
        d.polygon([(cx - r * 1.85, cy - r * 0.1), (cx + r * 1.85, cy - r * 0.1), (cx, cy + r * 1.9)], fill=a)
    elif kind == "arrow":
        yy = -s * 0.1 * math.sin(t * 5)
        d.polygon([(cx, cy - s + yy), (cx + s * 0.9, cy + yy), (cx + s * 0.35, cy + yy), (cx + s * 0.35, cy + s + yy), (cx - s * 0.35, cy + s + yy), (cx - s * 0.35, cy + yy), (cx - s * 0.9, cy + yy)], fill=b)
    elif kind == "clock":
        d.ellipse([cx - s, cy - s, cx + s, cy + s], fill=b, outline=a, width=int(s * 0.12))
        d.line([cx, cy, cx + s * 0.6 * math.cos(t * 3), cy + s * 0.6 * math.sin(t * 3)], fill=pal["ink"], width=int(s * 0.1))
        d.line([cx, cy, cx, cy - s * 0.7], fill=pal["ink"], width=int(s * 0.1))

def frame(t, spec):
    pal = dict(PAL); pal.update(spec.get("palette", {}))
    im = Image.new("RGB", (W * SS, H * SS)); d = ImageDraw.Draw(im)
    for y in range(0, H * SS, 8):
        d.rectangle([0, y, W * SS, y + 8], fill=_lerp(pal["top"], pal["bot"], y / (H * SS)))
    for i in range(9):  # drifting circles
        x = (W * ((i * 0.37 + 0.05 * t * (1 + i % 3)) % 1.2) - 60) * SS
        y = (H * ((i * 0.23 + 0.03 * t * (1 + i % 2)) % 1.0)) * SS
        r = (40 + 30 * (i % 4)) * SS
        d.ellipse([x - r, y - r, x + r, y + r], outline=_lerp(pal["top"], pal["ink"], 0.25), width=4 * SS)
    beats = spec["t"]["beats"]
    cur = None
    for b in beats:
        if t >= b["t"]: cur = b
    if cur:
        p = _bk((t - cur["t"]) / 0.45); s = 230 * SS * max(p, 0.01)
        _icon(d, cur["icon"], W / 2 * SS, 800 * SS, s, _c((t - cur["t"]) / 0.9), pal, t)
    return im.resize((W, H), Image.LANCZOS)
