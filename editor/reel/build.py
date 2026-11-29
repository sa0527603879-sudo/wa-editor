"""Moment + media index + design language -> Reel timeline (render/src/Reel.jsx).
General rules only; the design language (data) decides how a moment is treated:
- framing per shot: 'track' (crop follows the main person), 'fit' (whole frame), or 'stacked' panels
  (screen content on top, speaker below) when a small speaker shares the frame with a screen;
- camera: drift / push (slow keys) or punch-ins on emphasised words, within the language's zoom budget;
- emphasis: words that carry the point (numbers, long content words, words set off by pauses);
- effects: intro and impact events from the language; captions only from ASR words."""
import re, statistics, subprocess
import numpy as np
from editor.artdirect.tokens import resolve

STOP_EN = set("the a an and or but so of to in on at for with from by as is are was were be been being it its this that these those i you he she we they me my your our their not no yes do does did have has had will would can could should just very really like about into over than then there here what which who when where why how all any some more most much many one two".split())
STOP_HE = set("של את על עם זה זו זאת הוא היא הם הן אני אתה את אנחנו אתם לא כן גם כי אם או אבל אז יש אין היה היתה היו מה מי איך למה כל עוד רק כמו כדי אל מן עד בין לפני אחרי כך ככה שם פה כאן".split())

def _shot_ranges(idx, s, e):
    cuts = sorted({round(x["s"], 2) for x in idx["shots"] if s < x["s"] < e})
    edges = [s] + cuts + [e]
    return [(a, b) for a, b in zip(edges, edges[1:]) if b - a >= 0.4]

def _subject(idx, a, b):
    """Framing for [a,b]: median face centre and person box (normalised), or None when nobody usable is visible
    in at least half the samples."""
    faces, people, n = [], [], 0
    for smp in idx["vision"]["samples"]:
        if not a <= smp["t"] <= b:
            continue
        n += 1
        fs = [f for f in smp["faces"] if f["h"] > 0.04]
        ps = [p for p in smp["people"] if p["h"] > 0.3]
        if fs:
            f = max(fs, key=lambda f: f["w"] * f["h"]); faces.append((f["x"] + f["w"] / 2, f["y"] + f["h"] / 2, f["h"]))
        if ps:
            p = max(ps, key=lambda p: p["w"] * p["h"]); people.append((p["x"], p["y"], p["w"], p["h"]))
    if max(len(faces), len(people)) < 0.5 * max(n, 1):
        return None
    med = lambda xs, i: statistics.median(x[i] for x in xs)
    if people:
        px, py, pw, ph = (med(people, i) for i in range(4))
        fy = med(faces, 1) if faces else py + ph * 0.12
        return dict(cx=med(faces, 0) if faces else px + pw / 2, face_y=fy, person_w=pw, box=dict(x=px, y=py, w=pw, h=ph))
    fh = med(faces, 2)
    return dict(cx=med(faces, 0), face_y=med(faces, 1), person_w=fh * 2.2, box=None)

def _track_keys(subj, sw, sh, W, H, d, zoom_cfg, keep_right_of=None):
    """Zoom so the crop is ~1.35x the person's width, face on the upper third; slow drift/push from the language.
    keep_right_of: left edge (normalised) the crop must not cross, e.g. the slide next to a picture-in-picture speaker."""
    base = max(H / sh, W / sw)
    crop_w = W / base / sw
    zoom = min(2.0, max(1.0, crop_w / (subj["person_w"] * 1.35)))
    if keep_right_of is not None and subj["cx"] > keep_right_of:
        room = 2 * min(subj["cx"] - keep_right_of, 1 - subj["cx"])   # widest crop centred on the person that stays clear
        if room > 0:
            zoom = min(2.4, max(zoom, crop_w / room))
    vis_h = H / (base * zoom) / sh
    cy = subj["face_y"] + vis_h * (0.5 - 0.38)  # face centre slightly below the upper third keeps headroom
    k0 = dict(t=0, cx=subj["cx"], cy=cy, zoom=round(zoom, 3))
    style = (zoom_cfg or {}).get("style")
    if zoom_cfg and zoom_cfg.get("allowed") and style in ("drift", "push"):
        return [k0, dict(t=round(d, 2), cx=subj["cx"], cy=cy, zoom=round(zoom * zoom_cfg.get("max", 1.04), 3))]
    return [k0]

def content_rect(src_path, a, b, person_box, n=4):
    """Bounding box (normalised) of on-screen content next to a small speaker: slides, screen share, gameplay.
    1) flat panel: the largest rectangle-like region of the dominant flat tone (slides and most screens have one);
    2) fallback: densest edge region. The person's column is masked out. None when nothing clear."""
    import cv2
    frames = []
    for k in range(n):
        t = a + (b - a) * (k + 0.5) / n
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", src_path, "-frames:v", "1", "-vf", "scale=480:270,format=gray",
                              "-f", "rawvideo", "-"], capture_output=True).stdout
        if len(raw) == 480 * 270:
            frames.append(np.frombuffer(raw, np.uint8).reshape(270, 480))
    if not frames:
        return None
    x0, x1 = int(max(0, person_box["x"] - 0.03) * 480), int(min(1, person_box["x"] + person_box["w"] + 0.03) * 480)
    def norm(x, y, w, h, pad=0):
        x, y = max(0, x - pad), max(0, y - pad); w, h = min(480 - x, w + 2 * pad), min(270 - y, h + 2 * pad)
        return dict(x=x / 480, y=y / 270, w=w / 480, h=h / 270)
    g = np.median(np.stack(frames), axis=0).astype(np.uint8); keep = np.ones_like(g, bool); keep[:, x0:x1] = False
    hist = np.bincount((g[keep] // 6).ravel(), minlength=43); mode = int(np.argmax(hist)) * 6 + 3
    flat = ((np.abs(g.astype(int) - mode) <= 7) & keep).astype(np.uint8)
    flat = cv2.morphologyEx(flat, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))   # bridge text inside the panel
    flat = cv2.morphologyEx(flat, cv2.MORPH_OPEN, np.ones((17, 17), np.uint8))  # drop thin decoration attached to it
    nlab, lab, stats, _ = cv2.connectedComponentsWithStats(flat)
    if nlab > 1:
        i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA])); x, y, w, h, area = stats[i]
        if w * h >= 0.18 * 480 * 270 and area / (w * h) >= 0.72 and not (w > 0.97 * 480 and h > 0.97 * 270):
            return norm(x, y, w, h)
    acc = sum(cv2.Canny(f, 60, 160).astype(np.float32) / 255 for f in frames)
    m = (acc > 0).astype(np.uint8); m[:, x0:x1] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    nlab, lab, stats, _ = cv2.connectedComponentsWithStats(m)
    if nlab < 2:
        return None
    i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA])); x, y, w, h, area = stats[i]
    return norm(x, y, w, h, 6) if w * h >= 0.12 * 480 * 270 else None

def emphasis(words, lang, per_10s, min_gap=1.8):
    """Indexes of words that carry the point: numbers, long content words, words set off by a pause."""
    if not per_10s or not words:
        return []
    stop = STOP_HE if lang == "he" else STOP_EN
    scored = []
    for i, w in enumerate(words):
        tok = re.sub(r"[^\w֐-׿]", "", w["w"]).lower()
        if not tok or tok in stop or len(tok) < 3:
            continue
        before = w["s"] - words[i - 1]["e"] if i else 0.5
        after = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 0.5
        sc = (2.0 if re.search(r"\d", tok) else 0) + min(len(tok), 11) / 5 + (1.0 if before > 0.28 else 0) + (0.8 if after > 0.28 else 0) + (0.6 if re.search(r"[!?]$", w["w"]) else 0)
        scored.append((sc, i))
    budget = max(1, round(per_10s * (words[-1]["e"] - words[0]["s"]) / 10)); chosen = []
    for sc, i in sorted(scored, reverse=True):
        if all(abs(words[i]["s"] - words[j]["s"]) >= min_gap for j in chosen):
            chosen.append(i)
        if len(chosen) >= budget:
            break
    return sorted(chosen)

def caption_groups(words, max_words, t0, em=()):
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append((i, w))
        nxt_gap = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 9
        if len(cur) >= max_words or re.search(r"[.?!,:;]$", w["w"]) or nxt_gap > 0.45:
            groups.append(cur); cur = []
    if cur: groups.append(cur)
    # a group shorter than MIN_GROUP_S reads as a flash: merge it into its neighbour if that stays within max_words
    MIN_GROUP_S = 0.6; merged = []
    for g in groups:
        short = g[-1][1]["e"] - g[0][1]["s"] < MIN_GROUP_S
        if merged and (short or merged[-1][-1][1]["e"] - merged[-1][0][1]["s"] < MIN_GROUP_S) and len(merged[-1]) + len(g) <= max_words:
            merged[-1] = merged[-1] + g
        else:
            merged.append(g)
    em = set(em); out = []
    for g in merged:
        out.append(dict(s=round(g[0][1]["s"] - t0, 3), e=round(g[-1][1]["e"] - t0 + 0.12, 3),
                        words=[dict(w=x["w"], s=round(x["s"] - t0, 3), e=round(x["e"] - t0, 3), **({"em": True} if i in em else {})) for i, x in g]))
    for a, b in zip(out, out[1:]):  # no overlap, no flicker gaps under 0.25 s
        if b["s"] - a["e"] < 0.25: a["e"] = b["s"]
    return out

def hook_title(text, max_words=8):
    words = text.split()
    if len(words) <= max_words:
        return text.rstrip(",;:")
    cut = words[:max_words]
    for i in range(len(cut) - 1, 2, -1):  # end on a phrase break if one exists
        if re.search(r"[,;:]$", cut[i]): return " ".join(cut[:i + 1]).rstrip(",;:") + "…"
    return " ".join(cut) + "…"

def _stacked(T, subj, crect, sw, sh, d, zoom_cfg):
    """Two framed pictures between the letterbox bars: screen content on top, speaker below."""
    W, H = T["width"], T["height"]; bar = round((T.get("look") or {}).get("letterbox", 0) * H); gap = 14
    top_h = min(round(W * (crect["h"] * sh) / (crect["w"] * sw)), round((H - 2 * bar) * 0.5))
    sp_y = bar + top_h + gap; sp_h = H - bar - sp_y
    b = subj["box"]; aspect = W / sp_h
    src_w = min(1.0, max(b["w"] * 2.0, 0.24)); src_h = min(1.0, src_w * sw / sh / aspect)
    cx = min(1 - src_w / 2, max(src_w / 2, subj["cx"])); cy = min(1 - src_h / 2, max(src_h / 2, subj["face_y"] + src_h * 0.14))
    keys = None
    if zoom_cfg and zoom_cfg.get("allowed") and zoom_cfg.get("style") in ("drift", "push"):
        keys = [dict(t=0, zoom=1.0), dict(t=round(d, 2), zoom=zoom_cfg.get("max", 1.05))]
    return [dict(src=dict(x=cx - src_w / 2, y=cy - src_h / 2, w=src_w, h=src_h), dst=dict(x=0, y=sp_y, w=W, h=sp_h), keys=keys, punch=True),
            dict(src=crect, dst=dict(x=0, y=bar, w=W, h=top_h), keys=keys)]

def _framed(T, subj, crect, sw, sh, d, zoom_cfg):
    """Speaker as a framed portrait card on the ground: no upscaling past the source, generous margins.
    Returns (panels, caption_y) - the caption sits under the card."""
    W, H = T["width"], T["height"]; side = 110; y0 = 600; cw, ch = W - 2 * side, 820
    b = subj["box"]; aspect = cw / ch
    left_lim = (crect["x"] + crect["w"] + 0.012) if crect and crect["x"] + crect["w"] < b["x"] + 0.02 else 0.0
    src_h = min(1.0, b["h"] * 1.15); src_w = src_h * sh / sw * aspect
    right_lim = min(1.0, b["x"] + b["w"] + 0.012)   # a picture-in-picture panel ends just past the person
    room = 2 * min(subj["cx"] - left_lim, right_lim - subj["cx"])
    if src_w > room > 0:
        src_w = room; src_h = src_w * sw / sh / aspect
    cx = min(right_lim - src_w / 2, max(left_lim + src_w / 2, subj["cx"]))
    cy = min(1 - src_h / 2, max(src_h / 2, subj["face_y"] + src_h * 0.10))  # face centre at 40%: headroom for the hair
    keys = [dict(t=0, zoom=1.0), dict(t=round(d, 2), zoom=zoom_cfg.get("max", 1.03))] if zoom_cfg and zoom_cfg.get("allowed") else None
    panel = dict(src=dict(x=cx - src_w / 2, y=cy - src_h / 2, w=src_w, h=src_h), dst=dict(x=side, y=y0, w=cw, h=ch), keys=keys, radius=6)
    return [panel], y0 + ch + 75

def build(idx, moment, src_name, lang, language_id, footage_hue=None, with_title=True, meta=None, src_path=None):
    """meta: optional dict(speaker=..., role=..., series=...) for lower third and title label."""
    T = resolve(language_id, footage_hue=footage_hue); meta = meta or {}
    W_, H_ = T["width"], T["height"]; sw, sh = idx["probe"]["width"], idx["probe"]["height"]
    s, e = moment["s"], moment["e"]; zc = T["motion"]["zoom"]; fxc = T.get("fx") or {}
    words = idx["asr"]["words"][moment["i0"]:moment["i1"]]
    em = emphasis(words, lang, fxc.get("emphasis_per_10s", 0))
    # punch-ins are a subset of the emphasised words, capped by the language's zoom budget and spread evenly
    n_punch = int((e - s) / zc["per_seconds"]) if zc.get("allowed") and zc.get("style") == "punch" else 0
    punch_idx = set(em if len(em) <= n_punch else [em[round(k * (len(em) - 1) / max(1, n_punch - 1))] for k in range(n_punch)])
    clips, fx = [], []
    for a, b in _shot_ranges(idx, s, e):
        subj = _subject(idx, a, b); d = b - a
        clip = dict(src=src_name, **{"in": round(a, 3)}, out=round(b, 3), at=round(a - s, 3), sw=sw, sh=sh)
        crect = None
        if subj and subj.get("box") and subj["person_w"] < 0.33 and src_path:
            crect = content_rect(src_path, a, b, subj["box"])
        if crect and T["layout"].get("screen_speaker") == "stacked":
            clip["panels"] = _stacked(T, subj, crect, sw, sh, d, zc); clip["layout"] = "stacked"
        elif subj and subj.get("box") and subj["person_w"] < 0.33 and T["layout"].get("screen_speaker") == "framed":
            clip["panels"], cap_y = _framed(T, subj, crect, sw, sh, d, zc); clip["layout"] = "framed"
            T["caption"]["y"] = cap_y; T["title"]["y"] = 280; T["layout"]["lower_third_y"] = 420
        elif subj:
            edge = crect["x"] + crect["w"] + 0.012 if crect and crect["x"] + crect["w"] < subj["box"]["x"] + 0.02 else None
            clip["reframe"] = dict(mode="track", keys=_track_keys(subj, sw, sh, W_, H_, d, zc, keep_right_of=edge)); clip["layout"] = "track"
        else:
            vh = W_ * sh / sw
            clip["reframe"] = dict(mode="fit", top=round(T["safe"]["top"] + (T["caption"]["y"] - T["safe"]["top"] - vh) * 0.45)); clip["layout"] = "fit"
        if zc.get("allowed") and zc.get("style") == "punch" and clip["layout"] != "fit":
            imp = fxc.get("impact") or {}
            for i in sorted(punch_idx):
                t = words[i]["s"] - 0.04
                if a <= t < b - 0.6:
                    clip.setdefault("punch", []).append(dict(t=round(t - a, 3), d=1.1, amount=zc.get("max", 1.1)))
                    if imp: fx.append(dict(type="impact", kind="impact", t=round(t - s, 3), d=imp.get("seconds", 0.2), zoom_blur=imp.get("zoom_blur", 0), chromatic=imp.get("chromatic", 0)))
        clips.append(clip)
    intro = fxc.get("intro") or {}
    if intro.get("kind") and intro["kind"] != "none":
        fx.append(dict(type="intro", kind=intro["kind"], s=0.0, d=intro.get("seconds", 0.5), amount=intro.get("amount", 40)))
    cap_max = T["type"]["caption"]["max_words_per_line"] * T["type"]["caption"]["max_lines"]
    tl = dict(version=3, width=W_, height=H_, fps=30, duration=round(e - s, 3), lang=lang, tokens=T, clips=clips, fx=fx,
              captions=caption_groups(words, cap_max, s, em if T["caption"].get("emphasis", "none") != "none" else ()),
              titles=[], overlays=[], transitions=[])
    hs = T["title"].get("hook_seconds", 3.2)
    if with_title and moment.get("hook_text"):
        tl["titles"].append(dict(s=0.0, e=min(hs, e - s), text=hook_title(moment["hook_text"]), role="hook", label=meta.get("series")))
    if T["layout"].get("lower_third") and meta.get("speaker"):
        y = T["layout"].get("lower_third_y") or T["caption"]["y"] - round(T["type"]["caption"]["size"] * 5.2)
        tl["overlays"].append(dict(type="lower-third", s=min(hs + 0.4, e - s - 1), e=min(hs + 5.0, e - s), name=meta["speaker"], role=meta.get("role"), y=y))
    return tl

def build_audio(idx, moment, src_name, lang, language_id, label=None, envelope=None):
    """Audio-only source (podcast): designed plate + captions centred; same tokens and caption rules."""
    T = resolve(language_id); T["caption"]["y"] = round(T["height"] * 0.5); T["look"] = None
    # No footage: the type is the picture. Large, few words per line, words light up as they are spoken.
    cap = T["type"]["caption"]; cap.update(size=round(T["width"] * 0.098), max_words_per_line=3, max_lines=3, line_height=1.12)
    T["caption"].update(mode="phrase-karaoke", highlight="opacity", inactive_opacity=0.32)
    s, e = moment["s"], moment["e"]
    words = idx["asr"]["words"][moment["i0"]:moment["i1"]]
    cap_max = T["type"]["caption"]["max_words_per_line"] * T["type"]["caption"]["max_lines"]
    tl = dict(version=3, width=T["width"], height=T["height"], fps=30, duration=round(e - s, 3), lang=lang, tokens=T, clips=[],
              background=dict(kind="plate", ground="#0E1012", label=label),
              audio=dict(src=src_name, **{"in": round(s, 3)}, out=round(e, 3), envelope=envelope or [], envelope_fps=10),
              captions=caption_groups(words, cap_max, s), titles=[], transitions=[])
    if moment.get("hook_text") and moment.get("hook_authored"):  # a verbatim hook would only repeat the first caption
        tl["titles"].append(dict(s=0.0, e=min(3.2, e - s), text=hook_title(moment["hook_text"]), role="hook"))
    return tl
