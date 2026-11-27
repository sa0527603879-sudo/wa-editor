"""Original code-rendered animated scene (no generative video, no paid API).
A spec (JSON) drives it: palette, title beats, a bouncing round character walking past a
parallax skyline, and a meter that fills on beats. Pure Pillow, deterministic."""
import math
from PIL import Image, ImageDraw
W, H = 1080, 1920
SS = 2  # supersample

def _ease(t): t = max(0.0, min(1.0, t)); return 1 - (1 - t) ** 3
def _lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def frame(t, spec):
    pal = spec.get("palette", {"top": (255, 170, 90), "bot": (120, 60, 160), "body": (255, 205, 60), "ink": (30, 20, 40)})
    im = Image.new("RGB", (W * SS, H * SS)); d = ImageDraw.Draw(im)
    for y in range(0, H * SS, 8):
        d.rectangle([0, y, W * SS, y + 8], fill=_lerp(pal["top"], pal["bot"], y / (H * SS)))
    # sun
    sx, sy = W * SS * 0.78, (330 + 20 * math.sin(t * 1.2)) * SS
    d.ellipse([sx - 150 * SS, sy - 150 * SS, sx + 150 * SS, sy + 150 * SS], fill=(255, 236, 170))
    # parallax skyline (two layers)
    for layer, (spd, base, col) in enumerate([(40, 1150, (90, 50, 120)), (110, 1250, (60, 30, 90))]):
        off = (t * spd) % 300
        for i in range(-1, 6):
            x = (i * 300 - off) * SS; hh = (180 + 70 * ((i * 7 + layer * 3) % 4)) * SS
            d.rectangle([x, base * SS - hh, x + 240 * SS, H * SS], fill=col)
    d.rectangle([0, 1400 * SS, W * SS, H * SS], fill=(40, 25, 60))
    # character: round body, bounce, arms swing
    cx = (W / 2 + 120 * math.sin(t * 0.9)) * SS
    bounce = abs(math.sin(t * 5.0)) * 70
    squash = 1 + 0.08 * (1 - abs(math.sin(t * 5.0)))
    cy = (1180 - bounce) * SS; rx, ry = 150 * SS * squash, 170 * SS / squash
    d.ellipse([cx - 110 * SS, 1395 * SS, cx + 110 * SS, 1425 * SS], fill=(25, 15, 40))
    for sgn in (-1, 1):
        ang = math.sin(t * 5.0 + (0 if sgn < 0 else math.pi)) * 0.7
        ax, ay = cx + sgn * rx * 0.95, cy + 10 * SS
        d.line([ax, ay, ax + sgn * 80 * SS * math.cos(ang), ay + 90 * SS * math.sin(ang) + 40 * SS], fill=pal["ink"], width=26 * SS)
        d.line([cx + sgn * 60 * SS, cy + ry, cx + sgn * 60 * SS + 20 * SS * math.sin(t * 5.0) * sgn, cy + ry + 150 * SS - bounce * SS * 0.5], fill=pal["ink"], width=30 * SS)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=pal["body"], outline=pal["ink"], width=10 * SS)
    blink = 0.1 if (t % 3.2) < 0.12 else 1.0
    for sgn in (-1, 1):
        ex = cx + sgn * 55 * SS; ey = cy - 40 * SS
        d.ellipse([ex - 26 * SS, ey - 30 * SS * blink, ex + 26 * SS, ey + 30 * SS * blink], fill="white", outline=pal["ink"], width=5 * SS)
        d.ellipse([ex - 9 * SS + 8 * SS * math.sin(t), ey - 9 * SS, ex + 9 * SS + 8 * SS * math.sin(t), ey + 9 * SS], fill=pal["ink"])
    sm = 0.5 + 0.5 * math.sin(t * 2)
    d.arc([cx - 60 * SS, cy + 10 * SS, cx + 60 * SS, cy + (70 + 30 * sm) * SS], 20, 160, fill=pal["ink"], width=9 * SS)
    # meter on beats
    beats = spec.get("beats", [])
    for k, b in enumerate(beats):
        p = _ease((t - b["t"]) / 0.5)
        if p <= 0: continue
        bw = 760; x0 = (W - bw) / 2; y0 = 300 + k * 0
    if beats:
        cur = max([b for b in beats if t >= b["t"]], key=lambda b: b["t"], default=None)
        if cur:
            p = _ease((t - cur["t"]) / 0.5)
            x0, y0, bw = (W - 760) / 2 * SS, 150 * SS, 760 * SS
            d.rounded_rectangle([x0, y0, x0 + bw, y0 + 60 * SS], 30 * SS, fill=(30, 20, 40))
            prev = max([b["v"] for b in beats if b["t"] < cur["t"]], default=0)
            v = prev + (cur["v"] - prev) * p
            if v > 0.01:
                d.rounded_rectangle([x0, y0, x0 + bw * v, y0 + 60 * SS], 30 * SS, fill=(255, 214, 0))
    return im.resize((W, H), Image.LANCZOS)
