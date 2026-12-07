"""QA for studio timelines and renders. Two halves:

  pre-render (geometry, fast):  every text item vs the subject's real alpha, sampled every 0.1 s with the
                                same keys/anchors the renderer uses -> overlap must be 0 cells; type inside the
                                safe frame; every glyph present in the chosen font; text in logical order
                                (the transcript's own order, never reversed); SFX peaks on cuts; music source.
  post-render (picture/sound):  -14 LUFS (+-1) and true peak <= -1.2 dBTP on the final file; a 12-frame contact
                                sheet (4x3) for the visual pass; white-halo metric on the subject's edge band.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

from editor.engine import assets, layout
from editor.engine.mix import loudness

W, H = 1080, 1920
TP_MAX, I_TARGET, I_TOL = -1.2, -14.0, 1.0
HALO_MAX = 1.5   # thousand px of bright wall-like fringe in the worst frame (calibrated on the META test clip)
SEQ_BAD_MAX = 200  # px per frame where the rendered subject frame differs from its matte video


def _key_at(keys, t):
    from editor.engine.talking_head import _key_at as k
    return k(keys, t)


def _clip_at(clips, t):
    for c in clips:
        if c["at"] - 1e-6 <= t < c["at"] + (c["out"] - c["in"]):
            return c
    return None


def geometry(tl: dict, masks: np.ndarray, fps: float = 30.0, step: float = 0.1, bottom: int = 1600) -> dict:
    issues, worst = [], 0
    for n, it in enumerate(tl.get("type", [])):
        x0, y0, w, h = it["x"], it["y"], it["w"], it["h"]
        if x0 < 0 or y0 < 0 or x0 + w > W or y0 + h > bottom:
            issues.append({"item": n, "kind": "out_of_safe_frame", "rect": [x0, y0, w, h]})
        cx0, cy0 = max(0, x0 // layout.CELL), max(0, y0 // layout.CELL)
        cx1, cy1 = min(W // layout.CELL, (x0 + w) // layout.CELL + 1), min(H // layout.CELL, (y0 + h) // layout.CELL + 1)
        t = it["s"]; hit_max = 0; hit_t = None
        while t <= it["e"] - 1 / fps + 1e-6:
            c = _clip_at(tl["clips"], t)
            if c:
                src_t = c.get("mask_in", c["in"]) + (t - c["at"])
                fi = min(len(masks) - 1, max(0, int(round(src_t * fps))))
                x, y, z = _key_at(c["keys"], t)
                occ = layout.project(masks[fi], W, H, c["sw"], c["sh"], c["ax"], c["ay"], x, y, z)
                hit = int(occ[cy0:cy1, cx0:cx1].sum())
                if hit > hit_max:
                    hit_max, hit_t = hit, round(t, 2)
            t += step
        if hit_max:
            issues.append({"item": n, "kind": "text_over_subject", "cells": hit_max, "t": hit_t, "text": it["text"]})
        worst = max(worst, hit_max)
    return {"overlap_cells_max": worst, "issues": issues}


def glyphs(tl: dict) -> list:
    bad = []
    fmap = {f["id"]: f for f in tl.get("fonts", [])}
    cat = {f["id"]: f for f in assets.fonts()["fonts"]}
    for n, it in enumerate(tl.get("type", [])):
        f = fmap[it["font"]]
        entry = next((c for c in cat.values() if c["family"] == f["family"]), None)
        if not entry or not assets.supports(entry, it["text"]):
            bad.append({"item": n, "font": f["family"], "text": it["text"]})
    return bad


def logical_order(tl: dict, words: list) -> list:
    """Each item's words must appear in the transcript in the same order (catches reversed / shuffled Hebrew)."""
    norm = lambda s: "".join(ch for ch in s if ch.isalnum())
    seq = [norm(w["w"]) for w in words]
    bad = []
    for n, it in enumerate(tl.get("type", [])):
        toks = [norm(t) for t in it["text"].split() if norm(t)]
        pos = 0; ok = True
        for tk in toks:
            try:
                pos = seq.index(tk, pos) + 1
            except ValueError:
                ok = False; break
        if not ok:
            bad.append({"item": n, "text": it["text"]})
        # rendered line order must equal text order
        if " ".join(it["lines"]).split() != it["text"].split():
            bad.append({"item": n, "kind": "lines_reordered"})
    return bad


def sound(tl: dict) -> dict:
    s = tl.get("sound", {})
    m = s.get("music") or {}
    sfx = s.get("sfx", [])
    peak_err = [x for x in sfx if abs((x["at"] + x["peak_ms"] / 1000) - x["cut"]) > 1 / 30 + 1e-6 and x["at"] > 0]
    share = s.get("sfx_share", 0)
    return {"music_from_master": "MUSIC_MASTER" in Path(m.get("path", "")).parts if m else None,
            "sfx_peak_on_cut": not peak_err, "sfx_share": share,
            "sfx_share_ok": (0.25 <= share <= 0.45) if s.get("major_transitions", 0) >= 3 else True}


def pre(tl: dict, masks: np.ndarray, words: list) -> dict:
    g = geometry(tl, masks)
    r = {"geometry": g, "glyphs_missing": glyphs(tl), "order": logical_order(tl, words), "sound": sound(tl)}
    r["pass"] = (g["overlap_cells_max"] == 0 and not g["issues"] and not r["glyphs_missing"] and not r["order"]
                 and r["sound"]["sfx_peak_on_cut"] and r["sound"]["sfx_share_ok"] and r["sound"]["music_from_master"] is not False)
    return r


def visual_pre(tl: dict, english_allowed: bool = False) -> dict:
    """Fashion / visual mode: no text (iron rule 5), every cut on a measured beat, SFX rules, real music."""
    beats = [0.0] + tl["grid"]["beats"]
    off = [c["at"] for c in tl["clips"] if min(abs(c["at"] - b) for b in beats) > 1 / tl["fps"] + 1e-6]
    text = [t["text"] for t in tl.get("type", [])]
    snd = sound(tl)
    r = {"text_items": text, "text_ok": not text or (english_allowed and all(t.isascii() for t in text)),
         "cuts_off_beat": off, "sound": snd}
    r["pass"] = r["text_ok"] and not off and snd["sfx_peak_on_cut"] and snd["sfx_share_ok"] and snd["music_from_master"] is not False
    return r


def sheet(video: str, out_png: str, times: list[float]) -> str:
    """12 frames in a 4x3 grid at 270x480 each, with the time stamped under each tile."""
    from PIL import Image, ImageDraw
    tiles = []
    for t in times[:12]:
        p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", "-vf", "scale=270:480",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        im = Image.frombytes("RGB", (270, 480), p) if len(p) == 270 * 480 * 3 else Image.new("RGB", (270, 480))
        d = ImageDraw.Draw(im); d.rectangle([0, 456, 70, 480], fill=(0, 0, 0)); d.text((4, 460), f"{t:.1f}s", fill=(255, 255, 0))
        tiles.append(im)
    grid = Image.new("RGB", (270 * 4, 480 * 3), (20, 20, 20))
    for i, im in enumerate(tiles):
        grid.paste(im, ((i % 4) * 270, (i // 4) * 480))
    grid.save(out_png)
    return out_png


def fringe_score(rgba: np.ndarray) -> float:
    """Visible halo area (in 1000s of px, alpha-weighted): edge pixels that are wall-like (grey/white) and much
    brighter than the subject deep inside next to them. Catches glow between fingers / beside the head."""
    import cv2
    a = rgba[..., 3].astype(np.float32) / 255
    rgb = rgba[..., :3].astype(np.float32)
    lum = rgb.mean(-1); sat = rgb.max(-1) - rgb.min(-1)
    inner = cv2.erode((a > 0.97).astype(np.uint8), np.ones((31, 31), np.uint8)).astype(np.float32)
    den = cv2.blur(inner, (81, 81))
    est = cv2.blur(lum * inner, (81, 81)) / (den + 1e-4)
    bad = (a > 0.1) & (inner == 0) & (den > 0.03) & (sat < 16) & (lum - est > 40)
    return float((a * bad).sum() / 1000)


def seq_fidelity(seq_dir: str, webm: str, n: int = 12, w: int = 720, h: int = 1280) -> dict:
    """The WebP frames the renderer draws must match the matte video they were exported from (catches encoder
    block artifacts, e.g. libwebp conditional replenishment). Worst frame: px whose composite differs by > 40."""
    from PIL import Image
    files = sorted(Path(seq_dir).glob("*.webp"))
    idx = [int(len(files) * (k + 0.5) / n) for k in range(n)]
    sel = "+".join(f"eq(n,{i})" for i in idx)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-i", webm, "-vf", f"select='{sel}',format=rgba",
                          "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True).stdout
    ref = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 4).astype(np.float32)
    if len(ref) != len(idx):
        return {"bad_px_max": None, "frame": None, "pass": False, "error": f"decoded {len(ref)} of {len(idx)} frames"}
    worst, at = 0, None
    for i, r in zip(idx, ref):
        im = np.array(Image.open(files[i]).convert("RGBA")).astype(np.float32)
        d = np.abs(im[..., :3] * im[..., 3:4] - r[..., :3] * r[..., 3:4]).mean(-1) / 255
        bad = int((d > 40).sum())
        if bad > worst:
            worst, at = bad, i
    return {"bad_px_max": worst, "frame": at, "pass": worst < SEQ_BAD_MAX}


def _frames(subject: str, n: int, w: int, h: int):
    """n evenly spaced RGBA frames of what the renderer draws: the WebP sequence dir when given, else the webm."""
    p = Path(subject)
    if p.is_dir():
        from PIL import Image
        files = sorted(p.glob("*.webp"))
        for k in range(n):
            i = int(len(files) * (k + 0.5) / n)
            yield round(i / 30, 2), np.array(Image.open(files[i]).convert("RGBA"))
        return
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", subject], capture_output=True, text=True)
    dur = float(r.stdout.strip() or 1)
    for k in range(n):
        t = dur * (k + 0.5) / n
        raw = subprocess.run(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-ss", f"{t:.2f}", "-i", subject, "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True).stdout
        if len(raw) == w * h * 4:
            yield round(t, 2), np.frombuffer(raw, np.uint8).reshape(h, w, 4)


def halo(subject: str, n: int = 40, w: int = 720, h: int = 1280) -> dict:
    """Worst frame of n evenly spaced ones (moving hands are where halos show)."""
    worst, at = 0.0, None
    for t, fr in _frames(subject, n, w, h):
        sc = fringe_score(fr)
        if sc > worst:
            worst, at = sc, t
    # advisory only: on META_REEL_TEST this score is driven by legitimately white clothing (the shirt collar) and
    # does not separate a matte with a visible glow around the hands (out_th2) from the fixed one (out_th4); five
    # variants were tried (edge band, alpha band, visible brightness, outer ring, plate-colour contamination).
    # The halo gate is the 12-frame sheet + full-res frames reviewed by eye until a reliable metric exists.
    return {"fringe_kpx_max": round(worst, 2), "at": at, "advisory": True, "over": worst >= HALO_MAX}


def post(video: str, out_dir: str, tl: dict, subject_webm: str | None = None) -> dict:
    lv = loudness(video)
    items = tl.get("type", [])
    mids = [round((it["s"] + it["e"]) / 2, 2) for it in items] or [round(c["at"] + (c["out"] - c["in"]) / 2, 2) for c in tl.get("clips", [])]
    if len(mids) > 12:
        idx = np.linspace(0, len(mids) - 1, 12).round().astype(int)
        times = [mids[i] for i in idx]
    else:
        extra = list(np.linspace(0.3, tl["duration"] - 0.3, 12 - len(mids)))
        times = sorted(mids + [round(float(t), 2) for t in extra])
    sh = sheet(video, str(Path(out_dir) / "qa_sheet.png"), times)
    r = {"loudness": lv, "loudness_ok": lv["I"] is not None and abs(lv["I"] - I_TARGET) <= I_TOL and lv["TP"] <= TP_MAX,
         "sheet": sh, "sheet_times": times}
    if subject_webm and Path(subject_webm).exists():
        r["halo"] = halo(subject_webm)
        webm = Path(subject_webm).parent / "subject_cut.webm"
        if Path(subject_webm).is_dir() and webm.exists():
            r["seq_fidelity"] = seq_fidelity(subject_webm, str(webm))
    r["pass"] = r["loudness_ok"] and all(r.get(k, {}).get("pass", True) for k in ("halo", "seq_fidelity"))
    return r


if __name__ == "__main__":
    import sys
    tl = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
    print(json.dumps(post(sys.argv[2], str(Path(sys.argv[2]).parent), tl), ensure_ascii=False, indent=1))
