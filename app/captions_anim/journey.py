"""Scene 'journey': a round character travels through a parallax world; beats (anchored to narration words)
trigger actions with easing, expressions, particles and camera moves. Pure Pillow, deterministic.
T = {"end","setting","character","beats":[{"t","action"}]}. Actions: walk run jump surprise wave happy sad."""
import math
from PIL import Image, ImageDraw
W, H, SS = 1080, 1920, 2
GROUND = 1180
ACTIONS = {"walk": 0, "run": 0, "jump": 0.9, "surprise": 1.1, "wave": 1.8, "happy": 1.5, "sad": 2.2}
SETTINGS = {
    "dawn": dict(top=(255, 190, 120), bot=(255, 120, 130), sun=(255, 240, 190), hills=[(150, 80, 150), (110, 55, 130), (70, 35, 100)], sky="sun"),
    "day": dict(top=(90, 170, 255), bot=(200, 235, 255), sun=(255, 245, 150), hills=[(120, 200, 140), (70, 160, 110), (40, 120, 90)], sky="sun"),
    "night": dict(top=(10, 15, 45), bot=(50, 40, 110), sun=(235, 235, 255), hills=[(45, 40, 100), (30, 28, 80), (18, 16, 55)], sky="moon"),
    "dusk": dict(top=(70, 40, 120), bot=(255, 120, 90), sun=(255, 200, 120), hills=[(120, 50, 110), (80, 35, 90), (45, 25, 70)], sky="sun"),
    "sea": dict(top=(120, 210, 255), bot=(230, 250, 255), sun=(255, 245, 170), hills=[(60, 160, 210), (40, 120, 190), (25, 85, 160)], sky="sun"),
}
CHARS = {"bird": dict(body=(255, 205, 60), belly=(255, 235, 160), ear="tuft"), "fox": dict(body=(240, 130, 50), belly=(255, 225, 190), ear="point"),
         "cat": dict(body=(150, 160, 185), belly=(220, 225, 240), ear="point")}
INK = (35, 25, 50)

def _c(x, a=0.0, b=1.0): return max(a, min(b, x))
def _eo(t): t = _c(t); return 1 - (1 - t) ** 3
def _bk(t): t = _c(t); c = 1.8; return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2
def _lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def _active(t, T):
    cur = None
    for b in T["beats"]:
        if b["t"] <= t: cur = b
        else: break
    if cur is None: return "walk", 0.0
    dur = ACTIONS.get(cur["action"], 0)
    p = t - cur["t"]
    if dur and p > dur: return "walk", 0.0
    return cur["action"], p

def _speed(t, T):
    a, _ = _active(t, T)
    return 150 if a == "walk" else 330 if a == "run" else 0 if a in ("surprise", "sad", "wave") else 90

def _world_x(t, T):
    x, s = 0.0, 0.0
    while s < t:
        dt = min(0.05, t - s); x += _speed(s, T) * dt; s += dt
    return x

def _hills(d, wx, par, base, amp, col, seed):
    pts = [(0, H * SS)]
    for xi in range(0, W + 41, 40):
        u = (xi + wx * par) / 260.0
        y = base - amp * (0.5 + 0.5 * math.sin(u + seed)) - amp * 0.5 * math.sin(u * 2.3 + seed * 2)
        pts.append((xi * SS, y * SS))
    pts.append((W * SS, H * SS)); d.polygon(pts, fill=col)

def _cloud(d, x, y, s, col):
    for dx, dy, r in ((0, 0, 1), (0.9, -0.3, 1.2), (1.9, 0, 1), (0.9, 0.3, 1.1)):
        d.ellipse([(x + dx * s - s * r * 0.8) * SS, (y + dy * s - s * r * 0.55) * SS, (x + dx * s + s * r * 0.8) * SS, (y + dy * s + s * r * 0.55) * SS], fill=col)

def _props(d, t, T, wx, S):
    """Scenery in world space (parallax 0.8): trees/lamps on land settings, sailboats and palms on the sea setting."""
    k = SS; st = T.get("setting"); gcol = S["hills"][2]
    for i in range(6):
        x = (i * 330 - wx * 0.8) % (W + 660) - 330; by = GROUND + 5
        kind = (i * 7 + 3) % 3
        if st == "sea":
            if kind == 0:  # palm
                d.line([x * k, by * k, (x + 30) * k, (by - 330) * k], fill=(120, 80, 50), width=int(22 * k))
                for a in (-2.6, -1.9, -1.2, -0.5, 0.2):
                    ex, ey = x + 30 + math.cos(a) * 150, by - 330 + math.sin(a) * 70 + 40
                    d.line([(x + 30) * k, (by - 330) * k, ex * k, ey * k], fill=(40, 150, 90), width=int(18 * k))
            else:  # sailboat on the water band
                bob = math.sin(t * 1.6 + i) * 8; wy = 1040 + (i % 2) * 40 + bob
                d.polygon([((x - 70) * k, wy * k), ((x + 70) * k, wy * k), ((x + 45) * k, (wy + 34) * k), ((x - 45) * k, (wy + 34) * k)], fill=(235, 235, 245))
                d.line([x * k, wy * k, x * k, (wy - 150) * k], fill=(90, 70, 60), width=int(6 * k))
                d.polygon([((x + 8) * k, (wy - 145) * k), ((x + 8) * k, (wy - 8) * k), ((x + 85) * k, (wy - 8) * k)], fill=(255, 120, 110))
        elif kind == 2 and st == "night":  # street lamp with glow
            d.rectangle([(x - 7) * k, (by - 300) * k, (x + 7) * k, by * k], fill=_lerp(gcol, (0, 0, 0), 0.4))
            glow = 0.75 + 0.25 * math.sin(t * 3 + i)
            d.ellipse([(x - 46) * k, (by - 350) * k, (x + 46) * k, (by - 258) * k], fill=_lerp((255, 240, 170), (60, 50, 110), 0.55 - 0.3 * glow))
            d.ellipse([(x - 24) * k, (by - 328) * k, (x + 24) * k, (by - 280) * k], fill=(255, 240, 170))
        else:  # tree
            h = 230 + (i * 53) % 90; sway = math.sin(t * 1.2 + i) * 6
            d.rectangle([(x - 14) * k, (by - h) * k, (x + 14) * k, by * k], fill=_lerp(gcol, (60, 35, 25), 0.55))
            col = _lerp(gcol, (60, 190, 110), 0.5 if st != "night" else 0.1)
            for dx, dy, r in ((0, -h - 20, 90), (-60, -h + 30, 70), (60, -h + 30, 70)):
                d.ellipse([(x + dx + sway - r) * k, (by + dy - r) * k, (x + dx + sway + r) * k, (by + dy + r) * k], fill=col)

def _background(d, t, T, wx):
    S = SETTINGS.get(T.get("setting"), SETTINGS["dawn"])
    for y in range(0, H * SS, 8):
        d.rectangle([0, y, W * SS, y + 8], fill=_lerp(S["top"], S["bot"], (y / (H * SS)) ** 0.8 * 1.3 if y / (H * SS) < 0.77 else 1))
    if S["sky"] == "moon":
        for i in range(60):
            sx, sy = (i * 197) % W, (i * 331) % 760
            tw = 0.5 + 0.5 * math.sin(t * 2 + i)
            r = (1.5 + (i % 3)) * SS * (0.6 + 0.4 * tw)
            d.ellipse([sx * SS - r, sy * SS - r, sx * SS + r, sy * SS + r], fill=_lerp((120, 120, 180), (255, 255, 255), tw))
    rise = _eo(t / 3.0)
    sy = (520 - 120 * rise) * SS if T.get("setting") in ("dawn", "dusk") else 330 * SS
    d.ellipse([(800 - 130) * SS, sy - 130 * SS, (800 + 130) * SS, sy + 130 * SS], fill=S["sun"])
    cc = _lerp(S["bot"], (255, 255, 255), 0.7)
    for i in range(4):
        _cloud(d, ((i * 520 - wx * 0.08 - t * 12) % (W + 1000)) - 500, 250 + (i * 97) % 300, 90 + (i * 31) % 40, cc)
    _hills(d, wx, 0.25, 900, 150, S["hills"][0], 0.3)
    _hills(d, wx, 0.55, 1020, 130, S["hills"][1], 1.7)
    _hills(d, wx, 1.0, 1150, 90, S["hills"][2], 3.1)
    _props(d, t, T, wx, S)
    d.rectangle([0, (GROUND + 15) * SS, W * SS, H * SS], fill=_lerp(S["hills"][2], (0, 0, 0), 0.25))
    gcol = S["hills"][2]; dark = _lerp(gcol, (0, 0, 0), 0.45); light = _lerp(gcol, (255, 255, 255), 0.18)
    for y in range(GROUND + 15, H, 10):  # ground gradient with a lighter path
        q = (y - GROUND) / (H - GROUND); d.rectangle([0, y * SS, W * SS, (y + 10) * SS], fill=_lerp(_lerp(gcol, (0, 0, 0), 0.2), dark, q))
    d.polygon([(0, (GROUND + 70) * SS), (W * SS, (GROUND + 70) * SS), (W * SS, (GROUND + 250) * SS), (0, (GROUND + 250) * SS)], fill=_lerp(light, dark, 0.25))
    for i in range(9):  # stones and flowers move faster than the world (near layer)
        x = (i * 190 - wx * 1.35) % (W + 380) - 190; y = GROUND + 120 + (i * 83) % 110
        d.ellipse([(x - 34) * SS, (y - 12) * SS, (x + 34) * SS, (y + 14) * SS], fill=_lerp(light, (255, 255, 255), 0.15))
    for i in range(7):
        x = (i * 250 - wx * 1.9) % (W + 500) - 250; y = GROUND + 330 + (i * 137) % 330; h = 70 + (i * 41) % 60
        for k in (-1, 0, 1):
            d.polygon([((x + k * 18) * SS, (y + 20) * SS), ((x + k * 18 - 10) * SS, (y - h * (1 - abs(k) * 0.25)) * SS), ((x + k * 18 + 12) * SS, (y + 20) * SS)], fill=dark)
        if i % 2: d.ellipse([(x - 16) * SS, (y - h - 26) * SS, (x + 16) * SS, (y - h + 6) * SS], fill=_lerp(S["sun"], (255, 150, 170), 0.5))
    for i in range(-1, 9):  # foreground posts/grass tufts at full speed
        x = (i * 160 - wx) % (W + 320) - 160
        d.polygon([(x * SS, (GROUND + 15) * SS), ((x + 14) * SS, (GROUND - 40) * SS), ((x + 28) * SS, (GROUND + 15) * SS)], fill=S["hills"][2])

def _char(d, t, T, wx, dx=0.0, travel=False):
    ch = CHARS.get(T.get("character"), CHARS["bird"]); act, p = _active(t, T)
    cx, by = 540 + dx, GROUND
    hop = rot = 0.0; sx = sy = 1.0; arm = 0.0; eyes = "open"; mouth = "smile"
    stride = math.sin(wx / 38.0)
    moving = _speed(t, T) > 100 or travel
    if moving: hop = abs(stride) * (22 if act == "walk" else 38); rot = stride * (2 if act == "walk" else 5)
    if act == "jump":
        q = _c(p / ACTIONS["jump"]); hop = 380 * 4 * q * (1 - q)
        sy = 1 + 0.18 * math.sin(q * math.pi) if 0.12 < q < 0.88 else 0.8; sx = 2 - sy if sy != 1 else 1; mouth = "o"
    elif act == "surprise":
        k = _bk(p / 0.25); sy = 1 + 0.22 * k * (1 - _c((p - 0.4) / 0.7)); sx = 1 - 0.1 * k; eyes = "wide"; mouth = "o"; hop = 30 * math.sin(_c(p / 0.3) * math.pi)
    elif act == "wave":
        arm = math.sin(p * 11) * 0.5 + 0.5; hop = 8 * abs(math.sin(p * 4))
    elif act == "happy":
        hop = 70 * abs(math.sin(p * 7)) * (1 - _c(p / ACTIONS["happy"]) * 0.5); eyes = "happy"; arm = 0.5 + 0.5 * math.sin(p * 14)
    elif act == "sad":
        sy = 0.9 - 0.04 * _eo(p / 0.6); sx = 1.08; eyes = "sad"; mouth = "frown"; rot = -5 * _eo(p / 0.8)
    elif act == "run": mouth = "o" if stride > 0.6 else "smile"
    blink = (t % 3.2) < 0.12 and eyes == "open"
    rx, ry = 150 * sx, 150 * sy; cy = by - 38 - ry - hop
    ex = cx; k = SS
    sh = _c(1 - hop / 500) * 0.7 + 0.3
    d.ellipse([(cx - 130 * sh) * k, (by - 10) * k, (cx + 130 * sh) * k, (by + 30) * k], fill=_lerp((0, 0, 0), (60, 60, 80), 0.5))
    # feet
    for sgn in (-1, 1):
        lift = max(0, math.sin(wx / 38.0 * 1 + (0 if sgn < 0 else math.pi))) * (26 if moving else 0)
        fx = cx + sgn * 62
        d.ellipse([(fx - 44) * k, (by - 44 - lift - hop * (0.9 if act == "jump" else 0.2)) * k, (fx + 44) * k, (by - 4 - lift - hop * (0.9 if act == "jump" else 0.2)) * k], fill=INK)
    # arms
    for sgn in (-1, 1):
        a = arm if sgn > 0 else (0.15 if act in ("wave", "happy") else 0)
        ax, ay = cx + sgn * (rx - 6), cy + 20
        tipx, tipy = ax + sgn * 55, ay + 30 - a * 120
        d.line([ax * k, ay * k, tipx * k, tipy * k], fill=INK, width=int(26 * k)); d.ellipse([(tipx - 20) * k, (tipy - 20) * k, (tipx + 20) * k, (tipy + 20) * k], fill=INK)
    # ears / tuft
    if ch["ear"] == "point":
        for sgn in (-1, 1):
            d.polygon([((cx + sgn * 40) * k, (cy - ry + 25) * k), ((cx + sgn * 120) * k, (cy - ry - 70) * k), ((cx + sgn * 118) * k, (cy - ry + 55) * k)], fill=ch["body"])
    else:
        for i, a in enumerate((-0.4, 0, 0.4)):
            d.ellipse([(cx + math.sin(a) * 40 - 14) * k, (cy - ry - 52 + abs(a) * 40) * k, (cx + math.sin(a) * 40 + 14) * k, (cy - ry + 12) * k], fill=ch["body"])
    d.ellipse([(cx - rx) * k, (cy - ry) * k, (cx + rx) * k, (cy + ry) * k], fill=ch["body"])
    d.ellipse([(cx - rx * 0.62) * k, (cy + ry * 0.05) * k, (cx + rx * 0.62) * k, (cy + ry * 0.92) * k], fill=ch["belly"])
    # eyes
    for sgn in (-1, 1):
        exx, eyy = cx + sgn * 52, cy - 28
        if eyes == "happy":
            d.arc([(exx - 24) * k, (eyy - 18) * k, (exx + 24) * k, (eyy + 24) * k], 200, 340, fill=INK, width=int(9 * k))
        elif blink:
            d.line([(exx - 22) * k, eyy * k, (exx + 22) * k, eyy * k], fill=INK, width=int(8 * k))
        else:
            r = 34 if eyes == "wide" else 26
            d.ellipse([(exx - r) * k, (eyy - r) * k, (exx + r) * k, (eyy + r) * k], fill=(255, 255, 255))
            pr = 8 if eyes == "wide" else 13
            d.ellipse([(exx - pr + 4) * k, (eyy - pr + (6 if eyes == "sad" else 0)) * k, (exx + pr + 4) * k, (eyy + pr + (6 if eyes == "sad" else 0)) * k], fill=INK)
            if eyes == "sad": d.line([(exx - sgn * 26) * k, (eyy - 36 - sgn * 8) * k, (exx + sgn * 26) * k, (eyy - 22 + sgn * 8) * k], fill=INK, width=int(7 * k))
    my = cy + 40
    if mouth == "smile": d.arc([(cx - 36) * k, (my - 20) * k, (cx + 36) * k, (my + 28) * k], 20, 160, fill=INK, width=int(8 * k))
    elif mouth == "o": d.ellipse([(cx - 18) * k, my * k, (cx + 18) * k, (my + 44) * k], fill=INK)
    else: d.arc([(cx - 34) * k, (my + 10) * k, (cx + 34) * k, (my + 58) * k], 200, 340, fill=INK, width=int(8 * k))
    # effects
    if act == "surprise" and p < 0.9:
        s = _bk(p / 0.2); x, y = cx + 150, cy - ry - 70 - 20 * s
        d.rounded_rectangle([(x - 14 * s) * k, (y - 70 * s) * k, (x + 14 * s) * k, (y + 15 * s) * k], 8 * k, fill=(255, 70, 90)); d.ellipse([(x - 14 * s) * k, (y + 30 * s) * k, (x + 14 * s) * k, (y + 58 * s) * k], fill=(255, 70, 90))
    if act == "happy":
        for i in range(10):
            ang = i * 0.63 + p * 2; rr = 190 + 120 * _eo(p / 1.2) + (i % 3) * 25; a = _c(1 - p / 1.5)
            x, y = cx + math.cos(ang) * rr, cy - 20 + math.sin(ang) * rr * 0.8; s = (12 + (i % 3) * 5) * a
            d.polygon([(x * k, (y - s * 2) * k), ((x + s * 0.6) * k, (y - s * 0.6) * k), ((x + s * 2) * k, y * k), ((x + s * 0.6) * k, (y + s * 0.6) * k), (x * k, (y + s * 2) * k), ((x - s * 0.6) * k, (y + s * 0.6) * k), ((x - s * 2) * k, y * k), ((x - s * 0.6) * k, (y - s * 0.6) * k)], fill=(255, 245, 160))
    if act == "sad":
        gx, gy = cx, cy - ry - 190
        _cloud(d, gx - 150, gy, 95, (110, 120, 150))
        for i in range(14):
            q = (t * 1.6 + i * 0.37) % 1; x = gx - 190 + (i * 41) % 330; y = gy + 40 + q * (by - gy - 20)
            d.line([x * k, y * k, (x - 6) * k, (y + 26) * k], fill=(150, 190, 255), width=int(5 * k))
    return cy

CHAR_SCALE, GROUND_Y = 1.3, 1255

def _dx(t, T):
    end = T.get("end", 20)
    enter = -560 * (1 - _eo(t / 1.4)) if t < 1.4 else 0.0
    q = _c((t - (end - 1.5)) / 1.2); ex = 760 * q * q if q > 0 else 0.0
    return 45 * math.sin(t * 0.55) + enter + ex, (t < 1.4 or q > 0)

def frame(t, spec):
    T = spec["t"]; wx = _world_x(t, T)
    big = Image.new("RGB", (W * SS, H * SS)); d = ImageDraw.Draw(big)
    _background(d, t, T, wx)
    layer = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0)); dx, trav = _dx(t, T)
    _char(ImageDraw.Draw(layer), t, T, wx, dx, trav)
    x0, y0, x1, y1 = 540 - 650, GROUND - 1050, 540 + 650, GROUND + 80
    crop = layer.crop((x0 * SS, y0 * SS, x1 * SS, y1 * SS))
    sw, sh = int(crop.width * CHAR_SCALE), int(crop.height * CHAR_SCALE)
    crop = crop.resize((sw, sh), Image.LANCZOS)
    big.paste(crop, (int((540 - 650 * CHAR_SCALE) * SS), int((GROUND_Y - 1050 * CHAR_SCALE) * SS)), crop)
    act, p = _active(t, T)
    z = 1.0 + 0.05 * _c(t / max(T.get("end", 20), 1))  # slow push-in
    if act == "surprise": z += 0.16 * math.sin(_c(p / 0.9) * math.pi) ** 0.7
    if act == "happy": z += 0.05 * math.sin(_c(p / 1.5) * math.pi)
    cw, ch = W / z, H / z; cxm, cym = 540, 1000 - (z - 1) * 600
    x0 = _c(cxm - cw / 2, 0, W - cw); y0 = _c(cym - ch / 2, 0, H - ch)
    im = big.resize((W, H), Image.LANCZOS, box=(x0 * SS, y0 * SS, (x0 + cw) * SS, (y0 + ch) * SS)) if z > 1.0001 else big.resize((W, H), Image.LANCZOS)
    return im
