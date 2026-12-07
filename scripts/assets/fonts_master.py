"""Build FONTS_MASTER: validate every font glyph-by-glyph and classify it for the reel engine.

A font passes only if every character the captions can use has a real, non-empty glyph:
Hebrew letters incl. finals (27), digits, basic punctuation, and - for `latin_ok` -
A-Z/a-z. Fonts that miss anything are listed in `rejected` with the exact missing chars,
so the renderer can never fall back to tofu boxes.

Classes: Display_Poster, Luxury_Serif, Bold_Modern, Handwritten_Accent.

usage: python scripts/assets/fonts_master.py <hebrew-fonts dir> <out FONTS_MASTER> [--personal <dir>]...  (repeatable)
"""
import hashlib, json, shutil, sys
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.pens.boundsPen import BoundsPen

HEB = "אבגדהוזחטיכךלמםנןסעפףצץקרשת"
FINALS = "ךםןףץ"
DIGITS = "0123456789"
PUNCT = ".,!?:-\"'()%"
LATIN = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
EXTRA = "₪״׳–"  # nice to have, recorded only
REQUIRED = HEB + DIGITS + PUNCT
CLASSES = ("Display_Poster", "Luxury_Serif", "Bold_Modern", "Handwritten_Accent")


def glyph_ok(font, gs, ch):
    cmap = font.getBestCmap() or {}
    g = cmap.get(ord(ch))
    if g is None:
        return False
    if ch in " ":
        return True
    try:
        pen = BoundsPen(gs)
        gs[g].draw(pen)
        if pen.bounds is None:
            return False
        x0, y0, x1, y1 = pen.bounds
        return (x1 - x0) > 1 and (y1 - y0) > 1
    except Exception:  # noqa: BLE001
        return False


def check(path):
    f = TTFont(str(path), fontNumber=0, lazy=True)
    gs = f.getGlyphSet()
    miss = {k: [c for c in s if not glyph_ok(f, gs, c)] for k, s in
            (("hebrew", HEB), ("digits", DIGITS), ("punct", PUNCT), ("latin", LATIN), ("extra", EXTRA))}
    os2 = f["OS/2"] if "OS/2" in f else None
    weight = os2.usWeightClass if os2 else 400
    name = f["name"].getDebugName(1) or path.stem
    sub = f["name"].getDebugName(2) or ""
    upm = f["head"].unitsPerEm
    # x-height-ish proxy for Hebrew: height of 'ה' relative to UPM (big = posters read better)
    h = 0.0
    try:
        cmap = f.getBestCmap(); pen = BoundsPen(gs); gs[cmap[ord("ה")]].draw(pen)
        h = (pen.bounds[3] - pen.bounds[1]) / upm
    except Exception:  # noqa: BLE001
        pass
    f.close()
    return {"missing": miss, "weight": int(weight), "name": name, "subfamily": sub, "he_height": round(h, 3)}


def classify(fam, cat, weight, name):
    n = name.lower()
    if cat == "handwriting" or any(w in n for w in ("hand", "script", "kulmus", "sofer")):
        return "Handwritten_Accent"
    if cat == "serif":
        return "Luxury_Serif"
    if cat == "display":
        return "Display_Poster"
    if cat == "sans":
        return "Bold_Modern" if weight >= 600 else None
    return None  # ancient / liturgical / stam / mono: not for reels


def pick_files(rec, root):
    """The regular-ish face and the heaviest face of a family (static files only)."""
    files = [x for x in rec["files"] if x["file"].lower().endswith((".ttf", ".otf"))]
    if not files:
        return []
    files.sort(key=lambda x: x.get("weight") or 400)
    reg = min(files, key=lambda x: abs((x.get("weight") or 400) - 400) + (50 if x.get("variable") else 0)
              + (30 if "italic" in (x.get("style") or "").lower() else 0))
    heavy = max(files, key=lambda x: (x.get("weight") or 400) - (30 if "italic" in (x.get("style") or "").lower() else 0))
    out = [reg] + ([heavy] if heavy is not reg else [])
    return [(root / rec["dir"] / x["file"], x) for x in out]


NOVELTY = ("keyboard", "initials", "icons", "braille", "dingbat", "caladings")
SKIP_PERSONAL = ("braille", "icons", "caladings", "mono", "stam ", "rashi", "keter", "/community/", "cascadia", "cousine", "italic", "-color.")
SERIF_HINTS = ("frank", "david", "serif", "bona", "bellefair", "cardo", "tinos", "libertinus", "drugulin", "hadasim", "shofar", "hadar")
HAND_HINTS = ("amatic", "gveret", "dana yad", "playpen", "solitreo", "noa shalev", "hug", "sofer", "kulmus", "handjet")
DISPLAY_HINTS = ("karantina", "suez", "secular", "monumentim", "maarvon", "archay", "migdal", "shovav", "block", "fredoka")


def guess_category(fam, weight):
    n = fam.lower()
    if any(h in n for h in HAND_HINTS):
        return "handwriting"
    if any(h in n for h in SERIF_HINTS):
        return "serif"
    if any(h in n for h in DISPLAY_HINTS) or (n.startswith("rubik ") and n != "rubik"):
        return "display"
    return "sans"


def lic_files(p):
    return [x.name for x in p.parent.iterdir() if x.suffix.lower() in (".txt", ".md") and x.name.lower().startswith(("ofl", "license", "licence", "copying"))]


def personal_meta(p):
    """(family, category tag, licence, weight) from the font's own name table; None for variable masters."""
    try:
        f = TTFont(str(p), fontNumber=0, lazy=True)
    except Exception:  # noqa: BLE001
        return None
    if "fvar" in f:
        f.close(); return None
    fam = f["name"].getDebugName(16) or f["name"].getDebugName(1) or p.stem
    w = f["OS/2"].usWeightClass if "OS/2" in f else 400
    f.close()
    texts = ""
    for d in (p.parent, p.parent.parent):
        for x in d.glob("*"):
            if x.is_file() and x.suffix.lower() in (".txt", ".md") and x.name.lower().startswith(("ofl", "license", "licence")):
                texts += x.read_text(encoding="utf-8", errors="replace")[:4000]
    if "BeSimcha" in fam:
        lic = "OFL-1.1 (owner)"
    elif "Open Font License" in texts or "OFL" in texts[:200]:
        lic = "OFL-1.1"
    elif "GNU GENERAL PUBLIC" in texts.upper() or "/culmus/" in str(p).replace(chr(92), "/").lower():
        lic = "GPL-2.0+FE"
    elif "Apache" in texts:
        lic = "Apache-2.0"
    else:
        lic = "unverified (owner-provided; check before commercial use)"
    return fam, "personal-static", lic, int(w)


def meta_style(w):
    return {400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold", 900: "Black"}.get(w, str(w))


def main():
    src = Path(sys.argv[1]); out = Path(sys.argv[2])
    personal = [Path(sys.argv[i + 1]) for i, a in enumerate(sys.argv) if a == "--personal"]
    idx = json.loads((src / "fonts.json").read_text(encoding="utf-8"))["index"]
    jobs = []  # (family, category, licence, licence_files_dir, files)
    for rec in idx:
        if rec["script"] != "hebrew" or not rec["safe_commercial"]:
            continue
        jobs.append((rec["family"], rec["category"], rec["licence"], src / rec["dir"],
                     [(p, x.get("style"), rec.get("licence_files") or []) for p, x in pick_files(rec, src)], rec.get("designer")))
    seen = {(j[0].lower(), None) for j in jobs}
    for pdir in personal:
        for p in sorted(list(pdir.rglob("*.ttf")) + list(pdir.rglob("*.otf"))):
            low = str(p).lower().replace(chr(92), "/")
            if "_needs-licence-check" in low or "hebrew-fonts" in low or any(k in low for k in SKIP_PERSONAL):
                continue
            meta = personal_meta(p)
            if not meta:
                continue
            fam, cat, lic, w = meta
            if (fam.lower(), w) in seen or (fam.lower(), None) in seen and cat != "personal-static":
                continue
            seen.add((fam.lower(), w))
            jobs.append((fam, cat, lic, p.parent, [(p, meta_style(w), lic_files(p))], "owner" if lic == "OFL-1.1 (owner)" else ""))
    catalog, rejected = [], []
    for fam, cat, lic, ldir, files, designer in jobs:
        if any(k in fam.lower() for k in NOVELTY):
            rejected.append({"family": fam, "file": "*", "reason": "novelty face (glyphs are pictures, not letters)"}); continue
        for p, style, lfiles in files:
            if not p.exists():
                continue
            try:
                r = check(p)
            except Exception as e:  # noqa: BLE001
                rejected.append({"family": fam, "file": p.name, "reason": f"unreadable: {e}"}); continue
            m = r["missing"]
            hard = m["hebrew"] + m["digits"] + m["punct"]
            if hard:
                rejected.append({"family": fam, "file": p.name, "reason": "missing glyphs", "missing": "".join(hard)})
                continue
            c = cat
            if cat.startswith("personal"):  # owner fonts: guess from the family name and weight
                c = guess_category(fam, r["weight"])
            klass = classify(fam, c, r["weight"], r["name"] + " " + fam)
            if not klass:
                rejected.append({"family": fam, "file": p.name, "reason": f"category {c} (weight {r['weight']}) not used in reels"})
                continue
            if cat == "personal-static" and any(c["family"] == fam and c["weight"] == r["weight"] for c in catalog):
                continue
            dest = out / klass / fam.replace(" ", "_")
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest / p.name)
            for lf in lfiles:
                if (ldir / lf).exists():
                    shutil.copy2(ldir / lf, dest / lf)
            catalog.append({
                "id": f"{fam}:{p.stem}".replace(" ", "_"), "family": fam, "file": f"{klass}/{dest.name}/{p.name}",
                "class": klass, "source_category": cat, "style": style, "weight": r["weight"],
                "licence": lic, "designer": designer, "he_height": r["he_height"],
                "latin_ok": not m["latin"], "missing_latin": "".join(m["latin"]),
                "has_shekel": "₪" not in m["extra"], "has_geresh": "׳" not in m["extra"],
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest()[:16],
            })
    by = {k: sum(1 for c in catalog if c["class"] == k) for k in CLASSES}
    doc = {"generated": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
           "test_sets": {"hebrew": HEB, "finals": FINALS, "digits": DIGITS, "punct": PUNCT, "latin": LATIN},
           "rule": "a face is listed only if every Hebrew letter (incl. finals), digit and punctuation mark has a non-empty glyph; latin_ok=false faces are used only for text with no Latin letters",
           "counts": by, "fonts": catalog, "rejected": rejected}
    (out / "fonts_catalog.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print("passed", len(catalog), by, "rejected", len(rejected))
    for r in rejected[:400]:
        if r["reason"].startswith("missing") or r["reason"].startswith("unread"):
            print("  REJECT", r["family"], r["file"], r.get("missing", r["reason"]))


if __name__ == "__main__":
    main()
