"""Moment + media index + design language -> Reel timeline (render/src/Reel.jsx).
Per shot: 'track' (crop follows the main face/person) when a person is visible and large enough,
otherwise 'fit' (whole frame, nothing cropped: slides, wide shots). Captions only from ASR words."""
import re, statistics
from editor.artdirect.tokens import resolve

def _shot_ranges(idx, s, e):
    cuts = sorted({round(x["s"], 2) for x in idx["shots"] if s < x["s"] < e})
    edges = [s] + cuts + [e]
    return [(a, b) for a, b in zip(edges, edges[1:]) if b - a >= 0.4]

def _subject(idx, a, b):
    """Framing for [a,b]: median face centre, face height and person width (normalised), or None when
    nobody usable is visible in at least half the samples."""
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
            p = max(ps, key=lambda p: p["w"] * p["h"]); people.append((p["x"] + p["w"] / 2, p["y"], p["w"], p["h"]))
    if max(len(faces), len(people)) < 0.5 * max(n, 1):
        return None
    med = lambda xs, i: statistics.median(x[i] for x in xs)
    if people:
        cx, top, pw, ph = med(people, 0), med(people, 1), med(people, 2), med(people, 3)
        fy = med(faces, 1) if faces else top + ph * 0.12
        return dict(cx=med(faces, 0) if faces else cx, face_y=fy, person_w=pw)
    return dict(cx=med(faces, 0), face_y=med(faces, 1), person_w=med(faces, 2) * 2.2)

def _track_keys(subj, sw, sh, W, H):
    """Zoom so the crop is ~1.35x the person's width (never wider than needed, capped for quality),
    and place the face on the upper third line."""
    base = max(H / sh, W / sw)
    crop_w = W / base / sw                      # visible width (normalised) at zoom 1
    zoom = min(2.0, max(1.0, crop_w / (subj["person_w"] * 1.35)))
    vis_h = H / (base * zoom) / sh               # visible height (normalised)
    cy = subj["face_y"] + vis_h * (0.5 - 0.33)   # face lands on the upper third
    return [dict(t=0, cx=subj["cx"], cy=cy, zoom=round(zoom, 3))]

def caption_groups(words, max_words, t0):
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt_gap = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 9
        if len(cur) >= max_words or re.search(r"[.?!,:;]$", w["w"]) or nxt_gap > 0.45:
            groups.append(cur); cur = []
    if cur: groups.append(cur)
    # a group shorter than MIN_GROUP_S reads as a flash: merge it into its neighbour if that stays within max_words
    MIN_GROUP_S = 0.6; merged = []
    for g in groups:
        short = g[-1]["e"] - g[0]["s"] < MIN_GROUP_S
        if merged and (short or merged[-1][-1]["e"] - merged[-1][0]["s"] < MIN_GROUP_S) and len(merged[-1]) + len(g) <= max_words:
            merged[-1] = merged[-1] + g
        else:
            merged.append(g)
    groups = merged
    out = []
    for g in groups:
        out.append(dict(s=round(g[0]["s"] - t0, 3), e=round(g[-1]["e"] - t0 + 0.12, 3),
                        words=[dict(w=x["w"], s=round(x["s"] - t0, 3), e=round(x["e"] - t0, 3)) for x in g]))
    for a, b in zip(out, out[1:]):  # no overlap, no flicker gaps under 0.25 s
        b_s = b["s"]; a["e"] = min(a["e"], b_s) if b_s - a["e"] < 0.25 else a["e"]
    return out

def hook_title(text, max_words=8):
    words = text.split()
    if len(words) <= max_words:
        return text.rstrip(",;:")
    cut = words[:max_words]
    for i in range(len(cut) - 1, 2, -1):  # end on a phrase break if one exists
        if re.search(r"[,;:]$", cut[i]): return " ".join(cut[:i + 1]).rstrip(",;:") + "…"
    return " ".join(cut) + "…"

def build(idx, moment, src_name, lang, language_id, footage_hue=None, with_title=True):
    T = resolve(language_id, footage_hue=footage_hue)
    W_, H_ = T["width"], T["height"]; sw, sh = idx["probe"]["width"], idx["probe"]["height"]
    s, e = moment["s"], moment["e"]
    clips = []
    for a, b in _shot_ranges(idx, s, e):
        subj = _subject(idx, a, b)
        if subj:
            reframe = dict(mode="track", keys=_track_keys(subj, sw, sh, W_, H_))
        else:
            vh = W_ * sh / sw
            reframe = dict(mode="fit", top=round(T["safe"]["top"] + (T["caption"]["y"] - T["safe"]["top"] - vh) * 0.45))
        clips.append(dict(src=src_name, **{"in": round(a, 3)}, out=round(b, 3), at=round(a - s, 3), sw=sw, sh=sh, reframe=reframe))
    words = idx["asr"]["words"][moment["i0"]:moment["i1"]]
    cap_max = T["type"]["caption"]["max_words_per_line"] * T["type"]["caption"]["max_lines"]
    tl = dict(version=2, width=W_, height=H_, fps=30, duration=round(e - s, 3), lang=lang, tokens=T, clips=clips,
              captions=caption_groups(words, cap_max, s), titles=[], transitions=[])
    if with_title and moment.get("hook_text"):
        tl["titles"].append(dict(s=0.0, e=min(3.2, e - s), text=hook_title(moment["hook_text"]), role="hook"))
    return tl


def build_audio(idx, moment, src_name, lang, language_id, label=None, envelope=None):
    """Audio-only source (podcast): designed plate + captions centred; same tokens and caption rules."""
    T = resolve(language_id); T["caption"]["y"] = round(T["height"] * 0.5)
    # No footage: the type is the picture. Large, few words per line, words light up as they are spoken.
    cap = T["type"]["caption"]; cap.update(size=round(T["width"] * 0.098), max_words_per_line=3, max_lines=3, line_height=1.12)
    T["caption"].update(mode="phrase-karaoke", highlight="opacity", inactive_opacity=0.32)
    s, e = moment["s"], moment["e"]
    words = idx["asr"]["words"][moment["i0"]:moment["i1"]]
    cap_max = T["type"]["caption"]["max_words_per_line"] * T["type"]["caption"]["max_lines"]
    tl = dict(version=2, width=T["width"], height=T["height"], fps=30, duration=round(e - s, 3), lang=lang, tokens=T, clips=[],
              background=dict(kind="plate", ground="#0E1012", label=label),
              audio=dict(src=src_name, **{"in": round(s, 3)}, out=round(e, 3), envelope=envelope or [], envelope_fps=10),
              captions=caption_groups(words, cap_max, s), titles=[], transitions=[])
    if moment.get("hook_text") and moment.get("hook_authored"):  # a verbatim hook would only repeat the first caption
        tl["titles"].append(dict(s=0.0, e=min(3.2, e - s), text=hook_title(moment["hook_text"]), role="hook"))
    return tl
