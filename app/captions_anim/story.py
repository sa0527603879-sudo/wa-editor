"""Story scene: a yellow circle walks through a city, hits a lamp post, gets up and bows.
Timeline is driven by spec['t'] anchors (seconds) taken from the narration's word timings:
  walk_end (bump), fall_end, rise_end, bow_start. Pure Pillow, deterministic."""
import math
from PIL import Image, ImageDraw
W, H, SS = 1080, 1920, 2
INK = (30, 20, 40); BODY = (255, 205, 60)
def _c(x, a=0.0, b=1.0): return max(a, min(b, x))
def _e(t): t = _c(t); return 1 - (1 - t) ** 3
def _bk(t): t = _c(t); c = 1.70158; return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2
def _lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def state(t, T):
    """returns x offset, bounce, rotation(deg), squash_x, squash_y, stars, bow, camera shake"""
    bump, fall_end, rise_end, bow = T["bump"], T["fall_end"], T["rise_end"], T["bow"]
    shake = 0.0
    if t < bump:
        return dict(x=-330 + 330 * (t / bump), hop=abs(math.sin(t * 6)) * 60, rot=0, sx=1, sy=1, stars=0, bow=0, shake=0, walk=t)
    if t < fall_end:
        p = _c((t - bump) / (fall_end - bump))
        return dict(x=0 - 90 * _e(p), hop=0, rot=-90 * _e(p), sx=1 - 0.2 * math.sin(p * math.pi), sy=1 + 0.15 * math.sin(p * math.pi),
                    stars=p, bow=0, shake=18 * (1 - p) * math.sin(t * 60), walk=bump)
    if t < rise_end:
        p = (t - fall_end) / (rise_end - fall_end)
        return dict(x=-90 + 90 * _e(p), hop=40 * math.sin(_c(p) * math.pi), rot=-90 * (1 - _bk(p)), sx=1, sy=1, stars=1 - _c(p * 2), bow=0, shake=0, walk=bump)
    w2 = T.get("walk2")
    if w2 is not None and t >= w2:
        q = (t - w2) / 3.2
        return dict(x=-760 * (3 * _c(q) ** 2 - 2 * _c(q) ** 3), hop=abs(math.sin(t * 6)) * 50 * (1 - _c(q - 0.9) * 10) if q < 1 else 0, rot=0, sx=1, sy=1, stars=0, bow=0, shake=0, walk=t)
    bp = _c((t - bow) / 1.0)
    return dict(x=0, hop=0, rot=0, sx=1, sy=1, stars=0, bow=math.sin(bp * math.pi) * 25 if t >= bow else 0, shake=0, walk=bump + (t - rise_end))

def frame(t, spec):
    T = spec["t"]; S = state(t, T)
    im = Image.new("RGB", (W * SS, H * SS)); d = ImageDraw.Draw(im)
    pal_top, pal_bot = (255, 170, 90), (120, 60, 160)
    tt = _c(t / max(T.get("end", 20), 1))
    top = _lerp(pal_top, (255, 120, 120), tt * 0.6)
    for y in range(0, H * SS, 8):
        d.rectangle([0, y, W * SS, y + 8], fill=_lerp(top, pal_bot, y / (H * SS)))
    ox = S["shake"] * SS
    sx_, sy_ = W * SS * 0.78 + ox, 330 * SS
    d.ellipse([sx_ - 150 * SS, sy_ - 150 * SS, sx_ + 150 * SS, sy_ + 150 * SS], fill=(255, 236, 170))
    scroll = S["walk"] * 90 if t < T["bump"] else T["bump"] * 90
    for layer, (spd, base, col) in enumerate([(0.4, 1150, (90, 50, 120)), (1.0, 1250, (60, 30, 90))]):
        off = (scroll * spd) % 300
        for i in range(-1, 6):
            x = (i * 300 - off) * SS + ox; hh = (180 + 70 * ((i * 7 + layer * 3) % 4)) * SS
            d.rectangle([x, base * SS - hh, x + 240 * SS, H * SS], fill=col)
            for wy in range(3):
                d.rectangle([x + 30 * SS, base * SS - hh + (30 + wy * 60) * SS, x + 70 * SS, base * SS - hh + (60 + wy * 60) * SS], fill=(255, 220, 140) if (i + wy) % 2 else (140, 100, 170))
    d.rectangle([0, 1400 * SS, W * SS, H * SS], fill=(40, 25, 60))
    # lamp post (scrolls in, stops at bump point)
    px = W / 2 + 190 + max(0, (T["bump"] - t)) * 90
    d.rectangle([(px - 16) * SS + ox, 800 * SS, (px + 16) * SS + ox, 1400 * SS], fill=(20, 12, 30))
    d.ellipse([(px - 55) * SS + ox, 740 * SS, (px + 55) * SS + ox, 840 * SS], fill=(255, 236, 170) if not (T["bump"] <= t < T["fall_end"]) else (255, 255, 255))
    # character
    cx = (W / 2 - 60 + S["x"]) * SS + ox; base_y = 1395 * SS
    rx, ry = 140 * SS * S["sx"], 160 * SS * S["sy"]
    d.ellipse([cx - 120 * SS, 1388 * SS, cx + 120 * SS, 1420 * SS], fill=(25, 15, 40))
    ch = Image.new("RGBA", (800 * SS, 720 * SS), (0, 0, 0, 0)); cd = ImageDraw.Draw(ch)
    mx, my = 400 * SS, 300 * SS
    ph = t * 6
    for sgn in (-1, 1):  # legs
        sw = math.sin(ph + (0 if sgn < 0 else math.pi)) * 25 if (t < T["bump"] or t >= T.get("walk2", 1e9)) else 0
        cd.line([mx + sgn * 55 * SS, my + ry * 0.8, mx + sgn * 55 * SS + sw * SS, my + ry + 120 * SS], fill=INK, width=30 * SS)
    for sgn in (-1, 1):  # arms
        a = math.sin(ph + (math.pi if sgn < 0 else 0)) * 0.6 if (t < T["bump"] or t >= T.get("walk2", 1e9)) else (1.2 if S["stars"] > 0 else 0.3)
        cd.line([mx + sgn * rx * 0.9, my + 20 * SS, mx + sgn * (rx * 0.9 + 80 * SS * math.cos(a)), my + 20 * SS + 80 * SS * math.sin(a) + 40 * SS], fill=INK, width=26 * SS)
    cd.ellipse([mx - rx, my - ry, mx + rx, my + ry], fill=BODY, outline=INK, width=10 * SS)
    dazed = T["bump"] <= t < T["rise_end"]
    for sgn in (-1, 1):
        ex, ey = mx + sgn * 52 * SS, my - 35 * SS
        if dazed:
            cd.line([ex - 22 * SS, ey - 22 * SS, ex + 22 * SS, ey + 22 * SS], fill=INK, width=8 * SS); cd.line([ex - 22 * SS, ey + 22 * SS, ex + 22 * SS, ey - 22 * SS], fill=INK, width=8 * SS)
        else:
            bl = 0.1 if (t % 3.0) < 0.12 else 1.0
            cd.ellipse([ex - 25 * SS, ey - 29 * SS * bl, ex + 25 * SS, ey + 29 * SS * bl], fill="white", outline=INK, width=5 * SS)
            cd.ellipse([ex - 9 * SS, ey - 9 * SS, ex + 9 * SS, ey + 9 * SS], fill=INK)
    if dazed: cd.ellipse([mx - 25 * SS, my + 30 * SS, mx + 25 * SS, my + 65 * SS], outline=INK, width=8 * SS)
    elif t >= T["rise_end"]: cd.arc([mx - 70 * SS, my - 10 * SS, mx + 70 * SS, my + 80 * SS], 15, 165, fill=INK, width=9 * SS)
    else: cd.arc([mx - 55 * SS, my + 5 * SS, mx + 55 * SS, my + 60 * SS], 20, 160, fill=INK, width=9 * SS)
    ch = ch.rotate(S["rot"] - S["bow"], resample=Image.BICUBIC, center=(mx, my + ry))
    im.paste(ch, (int(cx - mx), int(base_y - (my + ry) - S["hop"] * SS)), ch)
    # stars
    if S["stars"] > 0:
        for k in range(4):
            a = t * 7 + k * math.pi / 2; r = 150 * SS
            x = cx + r * math.cos(a) * 1.1; y = base_y - 330 * SS + r * 0.35 * math.sin(a) - S["hop"] * SS
            s = 22 * SS * _c(S["stars"] * 2)
            d.polygon([(x, y - s), (x + s * .3, y - s * .3), (x + s, y), (x + s * .3, y + s * .3), (x, y + s), (x - s * .3, y + s * .3), (x - s, y), (x - s * .3, y - s * .3)], fill=(255, 245, 120))
    return im.resize((W, H), Image.LANCZOS)
