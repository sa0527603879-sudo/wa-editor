"""Asset libraries the engine reads: MUSIC_MASTER, FONTS_MASTER, SFX_MASTER (owner's computer + Drive copy).

They live outside git (licences forbid redistributing the files as they are). Default root:
~/Desktop/עריכת סרטונים ; override with WA_ASSETS_DIR.
"""
from __future__ import annotations

import json
import os
import random
from functools import lru_cache
from pathlib import Path

ROOT = Path(os.environ.get("WA_ASSETS_DIR") or (Path.home() / "Desktop" / "עריכת סרטונים"))


def root() -> Path:
    return ROOT


@lru_cache(maxsize=1)
def music() -> dict:
    return json.loads((ROOT / "MUSIC_MASTER" / "music_catalog.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def fonts() -> dict:
    return json.loads((ROOT / "FONTS_MASTER" / "fonts_catalog.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def sfx() -> dict:
    return json.loads((ROOT / "SFX_MASTER" / "catalog.json").read_text(encoding="utf-8"))


def font_path(f: dict) -> Path:
    return ROOT / "FONTS_MASTER" / f["file"]


def sfx_path(x: dict) -> Path:
    return ROOT / "SFX_MASTER" / x["category"] / x["filename"]


def music_path(t: dict) -> Path:
    return ROOT / "MUSIC_MASTER" / t["file"]


@lru_cache(maxsize=512)
def _cmap(path: str) -> frozenset:
    from fontTools.ttLib import TTFont
    f = TTFont(path, fontNumber=0, lazy=True)
    cm = frozenset((f.getBestCmap() or {}).keys())
    f.close()
    return cm


def supports(f: dict, text: str) -> bool:
    """Every visible character of `text` has a glyph in the font (no tofu, no silent fallback)."""
    cm = _cmap(str(font_path(f)))
    return all(ord(c) in cm for c in text if not c.isspace())


def pick_font(klass: str, text: str, rng: random.Random, prefer: list[str] | None = None, min_weight: int = 0) -> dict:
    cands = [f for f in fonts()["fonts"] if f["class"] == klass and f["weight"] >= min_weight]
    if prefer:
        pref = sorted((f for f in cands if f["family"] in prefer), key=lambda f: (prefer.index(f["family"]), -f["weight"]))
        cands = pref + [f for f in cands if f not in pref]
    else:
        rng.shuffle(cands)
    for f in cands:
        if supports(f, text):
            return f
    raise LookupError(f"no {klass} font covers {text!r}")


def pick_music(folder: str, min_s: float, rng: random.Random, exclude=()) -> dict:
    ts = [t for t in music()["tracks"] if t["folder"] == folder and t["duration_s"] >= min_s + 4 and t["id"] not in exclude
          and t.get("full_track", True)]
    ts.sort(key=lambda t: -t.get("grid_confidence", 0))
    top = ts[: max(3, len(ts) // 2)]
    return rng.choice(top)


def pick_sfx(categories: list[str], rng: random.Random, used: set, max_ms: int = 1700, shapes=None) -> dict:
    xs = [x for x in sfx()["files"] if x["category"] in categories and x["duration_ms"] <= max_ms
          and x["peak_ms"] <= 700 and (not shapes or x["shape"] in shapes)]
    fresh = [x for x in xs if x["id"] not in used] or xs
    x = rng.choice(fresh)
    used.add(x["id"])
    return x
