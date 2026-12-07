"""Talking-Head Pro: one person speaking to camera -> a studio reel.

  cut       silences + fillers (editor/reel/tighten) and duplicate takes / false starts (retakes)
  set       subject separated from the room (editor/fx/subject) over a studio plate (editor/fx/studio)
  beats     every phrase is a beat; compositions rotate so no two neighbours look alike:
            side-left / above / side-right / depth-top / close  - the subject physically moves
            (x, zoom) while the typographic story opens in the space it leaves
  type      the spoken phrase, set in a different font class + size per beat, placed ONLY in the
            largest free rectangle of the composition's zone (the face/body can never cover it)
  sound     original voice (never denoised), a real MUSIC_MASTER bed ducked under it, whooshes on
            30-40 % of the major transitions with the peak on the cut frame
"""
from __future__ import annotations

import json
import random
import shutil
from pathlib import Path

import numpy as np

from editor.engine import assets, layout, retakes
from editor.engine.mix import peak_align
from editor.fx import studio
from editor.reel import tighten

W, H, FPS = 1080, 1920, 30
SAFE_TOP, SAFE_BOTTOM, SIDE = 210, 1560, 56     # reel UI: top bar, caption/UI zone at the bottom, side margins
MARGIN = 34                                      # px between type and the subject's silhouette

# composition -> subject keys and the zone where type may go
COMPS = {
    "side_left":  {"x": 0.70, "y": 0.39, "z": 1.32, "zone": (SIDE, SAFE_TOP + 120, 620, SAFE_BOTTOM - 260), "cls": "Bold_Modern", "anim": "slide", "align": "right", "max": 150},
    "side_right": {"x": 0.30, "y": 0.39, "z": 1.32, "zone": (460, SAFE_TOP + 120, W - SIDE, SAFE_BOTTOM - 260), "cls": "Luxury_Serif", "anim": "slide", "align": "right", "max": 150},
    "above":      {"x": 0.50, "y": 0.60, "z": 1.22, "zone": (SIDE, SAFE_TOP, W - SIDE, 1000), "cls": "Luxury_Serif", "anim": "rise", "align": "center", "max": 170},
    "depth_top":  {"x": 0.50, "y": 0.63, "z": 1.48, "zone": (SIDE, SAFE_TOP, W - SIDE, 1000), "cls": "Display_Poster", "anim": "mask", "align": "center", "max": 260, "layer": "depth"},
    "close":      {"x": 0.50, "y": 0.47, "z": 1.78, "zone": (SIDE, SAFE_TOP, W - SIDE, 700), "cls": "Bold_Modern", "anim": "scale", "align": "center", "max": 120},
}
ROTATION = ["above", "side_left", "depth_top", "side_right", "close", "side_left", "above", "side_right", "depth_top"]
PACE = dict(max_gap=0.42, keep_gap=0.2, fillers=True)


SPLIT_BEFORE = {"כדי", "על", "אבל", "כי", "ואז", "אז", "אם", "כש", "בגלל", "לראות", "וגם", "רק", "so", "but", "and", "because", "to"}


def _split(c: list, max_words: int) -> list:
    """Split a long run where a reader would: at the biggest pause or before a clause word, roughly balanced."""
    if len(c) <= max_words:
        return [c]
    best, bi = -9.0, len(c) // 2
    for i in range(2, len(c) - 1):
        g = c[i]["s"] - c[i - 1]["e"]
        sc = 3 * g + (0.5 if _clean(c[i]["w"]) in SPLIT_BEFORE else 0) - 0.08 * abs(i - len(c) / 2)
        if sc > best:
            best, bi = sc, i
    return _split(c[:bi], max_words) + _split(c[bi:], max_words)


def _chunks(wo: list, max_words: int = 6, gap: float = 0.32) -> list[list[dict]]:
    """Phrases the way a person reads them: break on punctuation and pauses; a long run is split where a reader
    would; a lone connector ("ובסוף,") opens the next phrase instead of standing alone."""
    out, cur = [], []
    for w in wo:
        if cur and w["s"] - cur[-1]["e"] > gap:
            out.append(cur); cur = []
        cur.append(w)
        if w["w"].rstrip().endswith((",", ".", "?", "!", ":")):
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    joined, carry = [], []
    for k, c in enumerate(out):
        c = carry + c; carry = []
        if len(c) == 1 and k < len(out) - 1:
            carry = c; continue
        joined.append(c)
    if carry:
        if joined: joined[-1] = joined[-1] + carry
        else: joined.append(carry)
    return [p for c in joined for p in _split(c, max_words)]


def _clean(w: str) -> str:
    return w.strip().strip(",")  # keep . ? ! (they end sentences); drop dangling commas


def build(src: str, index: dict, sep_dir: str, out_dir: str, preset_id: str = "dark_edison_studio", seed: int = 7,
          music_folder: str = "05_Talking_Head_Clean_Bed", margin: int = MARGIN, fix: dict | None = None) -> dict:
    fix = fix or {}
    rng = random.Random(seed)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    sep = Path(sep_dir)
    preset = studio.presets()[preset_id]
    words = index["asr"]["words"]; dur = index["probe"]["duration"]
    # ---- cut: silences/fillers, then duplicate takes ----
    s0 = max(0.0, words[0]["s"] - 0.15); e0 = min(dur, words[-1]["e"] + 0.35)
    cut = tighten.plan(words, s0, e0, "he", dict(PACE), src)
    drops = retakes.find(words, "he")
    dropped_idx = {i for d in drops for i in d["words"]}
    if drops:
        cut.segments = retakes.subtract(cut.segments, [(d["a"] - 0.05, d["next_s"] - 0.1 if d["next_s"] else d["b"] + 0.1) for d in drops])
        cut.kept = [i for i in cut.kept if i not in dropped_idx]
        cut.out_s = sum(b - a for a, b in cut.segments); cut.cuts = len(cut.segments) - 1
    # a piece of audio with no kept word in it (a breath, a click) is not worth a cut
    kept_t = [(words[i]["s"], words[i]["e"]) for i in cut.kept]
    segs = [(x, y) for x, y in cut.segments if (y - x) >= 0.6 or any(ws < y and we > x for ws, we in kept_t)]
    if segs != cut.segments:
        cut.segments = segs; cut.out_s = sum(y - x for x, y in segs); cut.cuts = len(segs) - 1
    wo = [w for w in cut.words_out(words) if cut.to_out(w["s"]) < cut.out_s]
    total = round(cut.out_s * FPS) / FPS
    # ---- subject data ----
    bx = json.loads((sep / "boxes.json").read_text())
    masks = np.load(sep / "masks_small.npy")
    sw, sh = bx["w"], bx["h"]
    heads = np.array([x["head"] for x in bx["boxes"] if x["head"]])
    g_ax = float(np.median(heads[:, 0] + heads[:, 2] / 2)); g_ay = float(np.median(heads[:, 1] + heads[:, 3] / 2))

    def head_at(src_t):
        i = min(len(bx["boxes"]) - 1, max(0, int(round(src_t * bx["fps"]))))
        h = bx["boxes"][i]["head"]
        return h if h else [g_ax - 0.18, g_ay - 0.12, 0.36, 0.24]

    # ---- beats ----
    chunks = _chunks(wo)
    beats, prev = [], None
    rot = ROTATION[rng.randrange(len(ROTATION)):] + ROTATION
    ri = 0
    for k, ch in enumerate(chunks):
        comp = rot[ri % len(rot)]; ri += 1
        if comp == prev:
            comp = rot[ri % len(rot)]; ri += 1
        comp = fix.get("comp", {}).get(k, comp)
        if len(ch) >= 5 and comp in ("side_left", "side_right"):   # a long phrase needs width, not a narrow column
            comp = "above" if prev != "above" else "depth_top"
        s = ch[0]["s"] if k else 0.0
        e = chunks[k + 1][0]["s"] if k + 1 < len(chunks) else total
        beats.append({"k": k, "comp": comp, "s": round(s, 3), "e": round(e, 3), "words": ch}); prev = comp
    # anchors: the head centre during the beat, held near the clip-wide median (a wrong detection must not throw the frame)
    for b in beats:
        hs = np.array([head_at(cut.to_src(t)) for t in np.linspace(b["s"], max(b["s"] + 0.05, b["e"] - 0.05), 8)])
        ax = float(np.median(hs[:, 0] + hs[:, 2] / 2)); ay = float(np.median(hs[:, 1] + hs[:, 3] / 2))
        b["ax"] = float(np.clip(ax, g_ax - 0.05, g_ax + 0.05)); b["ay"] = float(np.clip(ay, g_ay - 0.05, g_ay + 0.05))
    accent = preset.get("accent", "#E8B26A")
    for attempt in range(4):   # a beat whose zone cannot hold its phrase at a readable size gets a roomier composition
        cps, acc = [], 0.0
        for x, y in cut.segments[:-1]:
            acc += y - x; cps.append(acc)
        keys, hard = _keys(beats, cps)
        clips = _clips(cut, beats, keys, sw, sh, preset)
        fonts_used, type_items, layout_log, failed = [], [], [], []
        frng = random.Random(seed * 31 + attempt)
        last_family = None
        for b in beats:
            r = _place(b, keys, cut, masks, sw, sh, margin, frng, last_family, total, accent)
            if r is None:
                failed.append(b); continue
            item, f, log = r
            last_family = f["family"]
            fid = next((u["id"] for u in fonts_used if u["cat_id"] == f["id"]), None)
            if not fid:
                fid = f"f{len(fonts_used)}"
                fonts_used.append({"id": fid, "cat_id": f["id"], "src": f"fonts/{Path(f['file']).name}", "path": str(assets.font_path(f)), "family": f["family"]})
            item["font"] = fid
            type_items.append(item); layout_log.append(log)
        if not failed:
            break
        for b in failed:
            i = b["k"]
            near = {beats[j]["comp"] for j in (i - 1, i + 1) if 0 <= j < len(beats)}
            order = ["above", "depth_top", "close", "side_left", "side_right"]
            nxt = next((c for c in order if c != b["comp"] and c not in near and c not in b.get("tried", ())), "above")
            b.setdefault("tried", []).append(b["comp"])
            layout_log.append({"beat": b["k"], "comp_from": b["comp"], "comp_to": nxt, "why": "no readable room"})
            b["comp"] = nxt
    # ---- transitions + sound ----
    fx = [{"kind": "leak", "t": 0.25, "d": 1.1, "seed": seed, "rgb": [255, 160, 80], "amount": 0.7}]
    used, sfx = set(), []
    for t in hard:
        fx.append({"kind": "whip", "t": t, "d": 0.32, "dir": rng.choice([-1, 1]), "amount": 9})
        x = assets.pick_sfx(["01_Whooshes_Transitions"], rng, used, max_ms=1500, shapes={"whoosh_arc", "transient_hit"})
        sfx.append({"path": str(assets.sfx_path(x)), "id": x["id"], "cut": round(t, 3), "peak_ms": x["peak_ms"],
                    "at": round(peak_align(t, x["peak_ms"]), 4), "gain_db": round(-12 - x["peak_dbfs"], 1), "why": "hard cut + whip"})
    if len(beats) > 2:   # closing beat: a burn into the last line
        fx.append({"kind": "burn", "t": beats[-1]["s"], "d": 0.7, "seed": seed + 3})
    major = len(beats) - 1
    # ---- music ----
    track = assets.pick_music(music_folder, total, rng)
    start = next((d for d in track["downbeats"] if d >= 2.0), 0.0)
    # bed sits ~17 dB under the voice; the sidechain ducks it a further few dB while words are spoken
    voice_i = -23.0
    try:
        from editor.engine.mix import loudness
        voice_i = loudness(src)["I"] or voice_i
    except Exception:  # noqa: BLE001
        pass
    music = {"path": str(assets.music_path(track)), "start": start, "gain_db": round((voice_i - 17) - (track["integrated_lufs"] or -14), 1),
             "id": track["id"], "title": track["title"], "artist": track["artist"], "bpm": track["bpm"], "licence": track["license"]}
    # ---- files for the renderer ----
    (out / "fonts").mkdir(exist_ok=True)
    for u in fonts_used:
        shutil.copy2(u["path"], out / u["src"])
    assemble(sep / "subject.webm", cut.segments, out / "subject_cut.webm")
    plate_src = Path(sep_dir).parent / "plates" / f"plate_{preset_id}.png"
    shutil.copy2(plate_src, out / "plate.png")
    tl = {"kind": "studio", "version": 1, "width": W, "height": H, "fps": FPS, "duration": total, "lang": "he",
          "fonts": [{"id": u["id"], "src": u["src"], "family": u["family"]} for u in fonts_used],
          "plate": {"src": "plate.png", "drift": 0.035}, "clips": clips,
          "bottom_fade": {"h": 0.30, "solid": 0.05, "rgb": "#0b0907" if preset_id != "clean_editorial" else "#d9d4cc"},
          "look": preset["picture"], "type": type_items, "fx": fx, "audio": {"src": "mix.m4a"},
          "edit": {**cut.report(), "retakes": [{"phrase": d["phrase"], "a": d["a"], "b": d["b"]} for d in drops]},
          "beats": [{k: b[k] for k in ("k", "comp", "s", "e", "ax", "ay", "hard_in")} for b in beats],
          "sound": {"music": music, "sfx": sfx, "major_transitions": major, "sfx_share": round(len(sfx) / max(1, major), 2)},
          "layout": layout_log, "preset": preset_id, "segments": cut.segments}
    return tl



MIN_SIZE = 64   # px at 1080 wide: smallest type that still reads on a phone


def _keys(beats, cut_points=()):
    keys, hard = [], []
    cands = [i for i in range(1, len(beats)) if beats[i]["comp"] != beats[i - 1]["comp"]]
    on_cut = [i for i in cands if any(abs(beats[i]["s"] - p) < 0.12 for p in cut_points)]
    want = max(1, round(0.34 * (len(beats) - 1)))
    pick, last = set(), -9
    for i in on_cut + [i for i in cands if i not in on_cut]:   # spread out: never two hard cuts in a row
        if len(pick) >= want: break
        if all(abs(i - j) >= 2 for j in pick):
            pick.add(i)
    for i, b in enumerate(beats):
        c = COMPS[b["comp"]]
        is_hard = i in pick
        if i == 0:
            keys.append({"t": 0.0, "x": c["x"], "y": c["y"], "z": c["z"] * 0.94})
            keys.append({"t": round(min(1.2, b["e"]), 3), "x": c["x"], "y": c["y"], "z": c["z"]})
        else:
            t0 = b["s"]
            if is_hard:
                keys.append({"t": round(t0 - 1 / FPS, 3), **{k: keys[-1][k] for k in ("x", "y", "z")}})
                keys.append({"t": round(t0, 3), "x": c["x"], "y": c["y"], "z": c["z"], "ease": "cut"})
                hard.append(t0)
            else:   # the move happens inside the gap between phrases, never under the words of the previous beat
                keys.append({"t": round(max(keys[-1]["t"] + 0.05, t0 - 0.05), 3), **{k: keys[-1][k] for k in ("x", "y", "z")}})
                keys.append({"t": round(t0 + 0.4, 3), "x": c["x"], "y": c["y"], "z": c["z"]})
        keys.append({"t": round(max(keys[-1]["t"] + 0.05, b["e"] - 0.06), 3), "x": c["x"], "y": c["y"], "z": c["z"] * 1.03})
        b["hard_in"] = is_hard
    return keys, hard


def _clips(cut, beats, keys, sw, sh, preset):
    clips, acc = [], 0.0
    for a, bsrc in cut.segments:
        seg_out0, seg_out1 = acc, acc + (bsrc - a)
        for b in beats:
            o0, o1 = max(seg_out0, b["s"]), min(seg_out1, b["e"])
            if o1 - o0 < 1 / FPS:
                continue
            clips.append({"src": "subject_cut.webm", "seq": "subject_seq", "alpha": True, "in": round(o0, 4), "out": round(o1, 4),
                          "mask_in": round(a + (o0 - seg_out0), 4), "at": round(o0, 4), "sw": sw, "sh": sh, "ax": round(b["ax"], 4), "ay": round(b["ay"], 4),
                          "keys": keys, "css": preset["subject"]["css"]})
        acc = seg_out1
    return clips


def _place(b, keys, cut, masks, sw, sh, margin, rng, last_family, total, accent):
    """Type for one beat: the largest free rectangle of the comp's zone over the whole beat (every 0.1 s)."""
    c = COMPS[b["comp"]]
    text_words = [_clean(w["w"]) for w in b["words"] if _clean(w["w"])]
    text = " ".join(text_words)
    occ = np.zeros((H // layout.CELL, W // layout.CELL), bool)
    for t in np.arange(b["s"], b["e"] + 1e-6, 0.1):
        x, y, z = _key_at(keys, t)
        fi = min(len(masks) - 1, int(round(cut.to_src(min(t, b["e"] - 0.01)) * FPS)))
        occ |= layout.project(masks[fi], W, H, sw, sh, b["ax"], b["ay"], x, y, z)
    occ = layout.grow(occ, margin)
    rect = layout.largest_free(occ, c["zone"])
    klass = c["cls"]
    f = assets.pick_font(klass, text, rng, prefer=_preferred(b["comp"], rng, avoid=last_family), min_weight=MINW.get(b["comp"], 400))
    side = b["comp"].startswith("side")
    if not rect or (side and rect[2] < 380):
        return None
    fit = layout.fit(text_words, str(assets.font_path(f)), rect[2], rect[3], c["max"], min_size=MIN_SIZE, max_lines=3 if side else 3)
    if not fit:
        return None
    rx, ry, rw, rh = rect
    bw, bh = fit["w"], fit["h"]
    if c["align"] == "center":
        x0 = rx + (rw - bw) / 2
    elif b["comp"] == "side_left":
        x0 = rx + max(0, (rw - bw) * 0.15)
    else:
        x0 = rx + (rw - bw) * 0.85
    y0 = ry + (rh - bh) * (0.42 if b["comp"].startswith("side") else 0.55)
    longest = max(range(len(fit["lines"])), key=lambda i: len(fit["lines"][i]))
    item = {"s": round(b["s"], 3), "e": round(min(total, b["e"]), 3), "text": text, "lines": fit["lines"],
            "font": None, "size": fit["size"], "weight": f["weight"], "line_height": fit["line_height"],
            "x": int(round(x0)), "y": int(round(y0)), "w": int(bw + 8), "h": int(bh), "align": "center" if c["align"] == "center" else "right",
            "anim": c["anim"], "layer": c.get("layer", "front"), "color": "#F4EFE6", "accent": accent,
            "accent_line": longest if len(fit["lines"]) > 1 else None, "comp": b["comp"], "family": f["family"], "klass": klass}
    if item["layer"] == "depth":
        item["color"] = "#EFE6D8"; item["shadow"] = "0 10px 40px rgba(0,0,0,0.35)"
    log = {"beat": b["k"], "comp": b["comp"], "rect": [int(v) for v in rect], "size": fit["size"], "lines": fit["lines"], "font": f["family"]}
    return item, f, log

MINW = {"side_left": 800, "close": 800, "side_right": 700, "depth_top": 400, "above": 700}
CAST = {   # per composition: a small coherent cast, rotated so neighbours never share a face (all OFL, full Hebrew)
    "side_left": ["Heebo", "Rubik", "Assistant", "Noto Sans Hebrew"],
    "close": ["Heebo", "Rubik", "Noto Sans Hebrew"],
    "side_right": ["Frank Ruhl Libre", "Noto Serif Hebrew", "Suez One"],
    "above": ["Frank Ruhl Libre", "Noto Serif Hebrew", "Bona Nova", "David Libre"],
    "depth_top": ["Karantina", "Secular One"],
}


def _preferred(comp, rng, avoid=None):
    c = list(CAST.get(comp, []))
    rng.shuffle(c)
    return [f for f in c if f != avoid] + [f for f in c if f == avoid]


def _key_at(keys, t):
    if t <= keys[0]["t"]:
        k = keys[0]; return k["x"], k["y"], k["z"]
    for a, b in zip(keys, keys[1:]):
        if t <= b["t"]:
            if b.get("ease") == "cut":
                u = 1.0
            else:
                u = (t - a["t"]) / max(1e-6, b["t"] - a["t"]); u = u * u * (3 - 2 * u)
            return tuple(a[f] + (b[f] - a[f]) * u for f in ("x", "y", "z"))
    k = keys[-1]; return k["x"], k["y"], k["z"]


SEQ_VERSION = 2   # bump when the frame export changes so cached sequences rebuild


def assemble(src: Path, segments: list, dst: Path) -> Path:
    """The separated subject cut into output order, one forward-only file (the renderer never seeks backwards
    inside an alpha VP9 stream, which Remotion's compositor handles badly). Cached by the segment list."""
    import hashlib
    import subprocess
    key = hashlib.sha1(json.dumps([src.stat().st_size, segments, SEQ_VERSION]).encode()).hexdigest()[:12]
    stamp = dst.with_suffix(".key")
    if dst.exists() and stamp.exists() and stamp.read_text() == key:
        return dst
    parts = [f"[0:v]trim={a:.4f}:{b:.4f},setpts=PTS-STARTPTS[v{k}]" for k, (a, b) in enumerate(segments)]
    graph = ";".join(parts) + ";" + "".join(f"[v{k}]" for k in range(len(segments))) + f"concat=n={len(segments)}:v=1:a=0,fps={FPS},format=yuva420p[v]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-c:v", "libvpx-vp9", "-i", str(src), "-filter_complex", graph, "-map", "[v]",
                    "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", "-g", "15", "-crf", "30", "-b:v", "0",
                    "-deadline", "good", "-cpu-used", "5", "-row-mt", "1", "-an", str(dst)], check=True)
    # frames as WebP with alpha: Remotion reads them as images (frame-accurate; its video extractor fails to find
    # frames in alpha VP9 at random positions - "no frame found at position", 4.0.547 on Windows)
    seq = dst.parent / "subject_seq"
    if seq.exists():
        for f in seq.glob("*.webp"):
            f.unlink()
    seq.mkdir(exist_ok=True)
    # bgra, not yuva420p: ffmpeg's libwebp encoder runs "conditional replenishment" on yuva420p input across an
    # image sequence and rewrites unchanged 16x16 blocks with stale grey data (visible grey squares on the body)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-c:v", "libvpx-vp9", "-i", str(dst), "-c:v", "libwebp", "-pix_fmt", "bgra",
                    "-quality", "90", "-compression_level", "2", "-start_number", "0", str(seq / "%06d.webp")], check=True)
    stamp.write_text(key)
    return dst


def _link(src: Path, dst: Path):
    if dst.exists():
        dst.unlink()
    try:
        import os
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)
