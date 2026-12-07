"""Studio set builder + colour presets (FX_PACK).

`plate(raw_rgb, preset)` turns the person-free background of a talking-head shot into a 1080x1920
studio set: deep defocus, darkening, colour tint, glows where the room's real lamps are, soft bokeh
bulbs, vignette. Everything is image processing on the owner's own footage - no stock, no AI images.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

GRADES = Path(__file__).resolve().parents[2] / "design" / "fx" / "grades.json"


def presets() -> dict:
    d = json.loads(GRADES.read_text(encoding="utf-8"))
    return {k: v for k, v in d.items() if not k.startswith("_")}


def _glow(canvas, x, y, r, rgb, strength):
    h, w = canvas.shape[:2]
    yy, xx = np.ogrid[:h, :w]
    d2 = ((xx - x) ** 2 + (yy - y) ** 2) / float(r * r)
    g = np.exp(-d2 * 2.2)[..., None] * strength
    canvas += g * np.array(rgb, np.float32)[None, None, :]


def _bulb(canvas, x, y, r, rgb, strength):
    """Bokeh disc: flat core with soft rim (defocused bulb), plus a wide halo."""
    h, w = canvas.shape[:2]
    y0, y1, x0, x1 = max(0, int(y - 3 * r)), min(h, int(y + 3 * r)), max(0, int(x - 3 * r)), min(w, int(x + 3 * r))
    yy, xx = np.ogrid[y0:y1, x0:x1]
    d = np.sqrt((xx - x) ** 2 + (yy - y) ** 2) / r
    core = np.clip(1.2 - d, 0, 1) ** 0.6
    halo = np.exp(-(d ** 2) / 3.0) * 0.35
    canvas[y0:y1, x0:x1] += ((core + halo) * strength)[..., None] * np.array(rgb, np.float32)[None, None, :]


def plate(raw_rgb: np.ndarray, preset: dict, size=(1080, 1920), seed: int = 7) -> np.ndarray:
    W, H = size
    P = preset["plate"]
    img = cv2.resize(raw_rgb, (W, H), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    lum = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    # lamps = the brightest small blobs of the real room (before darkening)
    lamps = []
    if P.get("glow_from_lamps"):
        thr = max(235.0, float(np.percentile(lum, 99.7)))
        m = (cv2.GaussianBlur(lum, (0, 0), 3) >= thr).astype(np.uint8)
        n, lab, stats, cent = cv2.connectedComponentsWithStats(m)
        for i in range(1, n):
            if 30 < stats[i, cv2.CC_STAT_AREA] < 0.02 * W * H:
                lamps.append((float(cent[i][0]), float(cent[i][1]), float(np.sqrt(stats[i, cv2.CC_STAT_AREA]))))
    k = int(P.get("blur", 20)) * 2 + 1
    img = cv2.GaussianBlur(img, (k, k), 0)
    g = img.mean(axis=2, keepdims=True)
    img = img * (1 - P.get("desat", 0.5)) + g * P.get("desat", 0.5)
    img = img * P.get("darken", 0.3) * (np.array(P.get("tint", [255, 255, 255]), np.float32) / 255.0)
    add = np.zeros_like(img)
    for x, y, r in lamps[:4]:
        _glow(add, x, y, max(90.0, r * 6), P.get("bulbs", {}).get("rgb", [255, 180, 100]) if P.get("bulbs") else [255, 200, 150],
              0.55 * P["glow_from_lamps"])
    if P.get("sun"):
        s = P["sun"]; _glow(add, s["xy"][0] * W, s["xy"][1] * H, s["r"] * W, s["rgb"], 0.75)
    b = P.get("bulbs")
    if b:
        rng = np.random.default_rng(seed)
        zx0, zy0, zx1, zy1 = b["zone"]
        for i in range(b["count"]):
            x = rng.uniform(zx0 + 0.04, zx1 - 0.04) * W; y = rng.uniform(zy0 + 0.03, zy1) * H
            r = rng.uniform(*b["size"]) * (W / 1080)
            rgb = b.get("rgb2") if b.get("rgb2") and i % 2 else b["rgb"]
            _bulb(add, x, y, r, rgb, rng.uniform(0.35, 0.7))
    img = img + add
    if P.get("vignette"):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H * 0.45) / (H * 0.6)) ** 2)
        img *= (1 - P["vignette"] * np.clip(d - 0.35, 0, 1) ** 1.4)[..., None]
    # gentle film-like shoulder instead of hard clipping
    img = 255 * (1 - np.exp(-img / 210.0)) / (1 - np.exp(-255 / 210.0))
    noise = np.random.default_rng(seed + 1).normal(0, 2.2, img.shape[:2])[..., None]  # dither: no banding in dark gradients
    return np.clip(img + noise, 0, 255).astype(np.uint8)


def build_plates(raw_png: str, out_dir: str, ids=None) -> dict:
    # PIL, not cv2.imread/imwrite: OpenCV cannot open non-ASCII paths on Windows (returns None / writes nothing)
    from PIL import Image
    raw = np.array(Image.open(raw_png).convert("RGB"))
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    res = {}
    for k, p in presets().items():
        if ids and k not in ids:
            continue
        f = out / f"plate_{k}.png"
        Image.fromarray(plate(raw, p)).save(f)
        res[k] = str(f)
    return res
