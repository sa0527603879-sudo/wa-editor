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
    """Median centre of the largest face (else person) in [a,b], or None when nobody usable is visible."""
    pts = []
    for smp in idx["vision"]["samples"]:
        if a <= smp["t"] <= b:
            faces = [f for f in smp["faces"] if f["h"] > 0.06]
            people = [p for p in smp["people"] if p["h"] > 0.35]
            if faces:
                f = max(faces, key=lambda f: f["w"] * f["h"]); pts.append((f["x"] + f["w"] / 2, f["y"] + f["h"] * 0.9))
            elif people:
                p = max(people, key=lambda p: p["w"] * p["h"]); pts.append((p["x"] + p["w"] / 2, p["y"] + p["h"] * 0.3))
    n = sum(1 for smp in idx["vision"]["samples"] if a <= smp["t"] <= b)
    if not pts or len(pts) < 0.5 * max(n, 1):
        return None
    return statistics.median(p[0] for p in pts), statistics.median(p[1] for p in pts)

def caption_groups(words, max_words, t0):
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt_gap = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 9
        if len(cur) >= max_words or re.search(r"[.?!,:;]$", w["w"]) or nxt_gap > 0.45:
            groups.append(cur); cur = []
    if cur: groups.append(cur)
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
            reframe = dict(mode="track", keys=[dict(t=0, cx=subj[0], cy=min(0.6, max(0.35, subj[1])), zoom=1.0)])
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
