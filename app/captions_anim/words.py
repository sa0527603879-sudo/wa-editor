"""Word-synced animated Hebrew captions for animation reels.
Words come from word-level timestamps; text is never invented. Frames are drawn with
Pillow+raqm (RTL per word, words placed right-to-left by us, so no double bidi).
Entrance: slide-up + overshoot scale + fade. Active word: highlighted + pop. Exit: quick fade."""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
BAND_Y, BAND_H = 1080, 400          # caption band, centre ~ y=1280
FONT = str(Path(__file__).parent / "Rubik.ttf")
FILL = (255, 255, 255, 255); ACTIVE = (255, 214, 0, 255); OUTLINE = (12, 12, 20, 255)
MAX_WORDS = 3; MAX_W = 900; SIZE = 96; GAP_BREAK = 0.38; MIN_HOLD = 0.35
_FC = {}

def font(size):
    if size not in _FC:
        f = ImageFont.truetype(FONT, size)
        try: f.set_variation_by_axes([900])  # Rubik Black
        except Exception: pass
        _FC[size] = f
    return _FC[size]

def _width(ws):
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    f = font(SIZE)
    return sum(measure(d, w["w"], f) for w in ws) + int(SIZE * 0.28) * (len(ws) - 1)

def group_words(words):
    """2-4 words per group; break on sentence punctuation or pause."""
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        end_punct = w["w"][-1] in ".?!:"
        pause = nxt is not None and nxt["s"] - w["e"] > GAP_BREAK
        long_ = len(cur) >= MAX_WORDS or (nxt is not None and _width(cur + [nxt]) > MAX_W)
        if nxt is None or end_punct or pause or long_:
            groups.append(cur); cur = []
    out = []
    for g in groups:
        if out and len(g) == 1 and len(out[-1]) < MAX_WORDS and g[0]["s"] - out[-1][-1]["e"] < GAP_BREAK \
                and out[-1][-1]["w"][-1] not in ".?!:" and _width(out[-1] + g) <= MAX_W:
            out[-1].extend(g)
        else:
            out.append(g)
    return out

def ease_out_back(t, s=1.6):
    t = max(0.0, min(1.0, t)) - 1
    return 1 + (s + 1) * t ** 3 + s * t ** 2

def measure(d, text, f):
    b = d.textbbox((0, 0), text, font=f, direction="rtl", stroke_width=10)
    return b[2] - b[0]

def draw_frame(groups, t):
    band = Image.new("RGBA", (W, BAND_H), (0, 0, 0, 0))
    for gi, g in enumerate(groups):
        gs, ge = g[0]["s"], max(g[-1]["e"], g[0]["s"] + MIN_HOLD)
        nxt = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else None
        if nxt is not None: ge = min(ge, max(nxt, gs + 0.1))  # never overlap the next group's text
        if not (gs <= t <= ge + 0.10) or (nxt is not None and t >= nxt):
            continue
        a_in = (t - gs) / 0.14
        k = ease_out_back(a_in)
        alpha = max(0.0, min(1.0, a_in * 1.5))
        out = 1.0 if t <= ge else max(0.0, 1 - (t - ge) / 0.10)
        alpha *= out
        slide = (1 - max(0.0, min(1.0, a_in))) * 34
        size = int(SIZE * (0.82 + 0.18 * k) * (0.96 + 0.04 * out))
        layer = Image.new("RGBA", (W, BAND_H), (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
        ws = [measure(ld, w["w"], font(size)) for w in g]
        space = int(size * 0.28); total = sum(ws) + space * (len(g) - 1)
        if total > MAX_W:
            size = int(size * MAX_W / total)
            ws = [measure(ld, w["w"], font(size)) for w in g]; space = int(size * 0.28)
            total = sum(ws) + space * (len(g) - 1)
        x = (W + total) / 2  # RTL: first word on the right
        cy = BAND_H / 2 + slide
        for w, wd in zip(g, ws):
            active = w["s"] <= t < max(w["e"], w["s"] + 0.12)
            ff = font(int(size * (1.10 if active else 1.0)))
            cx = x - wd / 2
            ld.text((cx, cy + 6), w["w"], font=ff, fill=(0, 0, 0, 110), anchor="mm",
                    direction="rtl", stroke_width=10, stroke_fill=(0, 0, 0, 110))
            ld.text((cx, cy), w["w"], font=ff, fill=ACTIVE if active else FILL, anchor="mm",
                    direction="rtl", stroke_width=10, stroke_fill=OUTLINE)
            x -= wd + space
        if alpha < 1:
            r, gc, b, a = layer.split(); a = a.point(lambda v: int(v * alpha)); layer = Image.merge("RGBA", (r, gc, b, a))
        band = Image.alpha_composite(band, layer)
    return band

def main(words_json, out_dir, dur, fps=30):
    words = json.load(open(words_json))
    groups = group_words(words)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    for i in range(int(dur * fps)):
        draw_frame(groups, i / fps).save(out / f"{i:05d}.png", compress_level=1)
    return groups

if __name__ == "__main__":
    g = main(sys.argv[1], sys.argv[2], float(sys.argv[3]))
    for x in g: print(round(x[0]["s"], 2), " ".join(w["w"] for w in x))


import difflib, re as _re
def _norm(t): return _re.sub(r"[^\w]", "", t)

def align_correct(words, script):
    """Replace recognised words by the owner's script words (spelling), keep timing.
    1:1 where lengths match; otherwise the span's time is split across the script words."""
    sw = script.split()
    a = [_norm(w["w"]) for w in words]; b = [_norm(t) for t in sw]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                out.append({"w": sw[j1 + k], "s": words[i1 + k]["s"], "e": words[i1 + k]["e"]})
        elif op in ("replace", "insert") and j2 > j1:
            s0 = words[i1]["s"] if i1 < len(words) else words[-1]["e"]
            e0 = words[i2 - 1]["e"] if i2 > i1 else s0 + 0.3 * (j2 - j1)
            n = j2 - j1; step = (e0 - s0) / n
            for k in range(n):
                out.append({"w": sw[j1 + k], "s": round(s0 + k * step, 3), "e": round(s0 + (k + 1) * step, 3)})
        # delete: recognised words not in script are dropped
    return out


def align_report(asr_words, script):
    """Conservative check of what the audio actually said vs the intended script.
    Returns {"matched","total","mismatches":[{"script","heard"}], "ok": bool}. Never edits the audio claim:
    a non-ok report means the narration has pronunciation/omission defects (or ASR errors) that need
    regeneration or independent listening before the captions may be called exact."""
    sw = script.split()
    a = [_norm(w["w"]) for w in asr_words]; b = [_norm(t) for t in sw]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    mism, matched = [], 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal": matched += j2 - j1
        else: mism.append({"script": " ".join(sw[j1:j2]), "heard": " ".join(w["w"] for w in asr_words[i1:i2])})
    return {"matched": matched, "total": len(sw), "mismatches": mism, "ok": not mism}
