"""Build FONTS_MASTER: validate every font glyph-by-glyph and classify it for the reel engine.

A font passes only if every character the captions can use has a real, non-empty glyph:
Hebrew letters incl. finals (27), digits, basic punctuation, and - for `latin_ok` -
A-Z/a-z. Fonts that miss anything are listed in `rejected` with the exact missing chars,
so the renderer can never fall back to tofu boxes.

Classes: Display_Poster, Luxury_Serif, Bold_Modern, Handwritten_Accent.

usage: python scripts/assets/fonts_master.py <hebrew-fonts dir> <out FONTS_MASTER> [--personal <dir>]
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


def main():
    src = Path(sys.argv[1]); out = Path(sys.argv[2])
    personal = Path(sys.argv[sys.argv.index("--personal") + 1]) if "--personal" in sys.argv else None
    idx = json.loads((src / "fonts.json").read_text(encoding="utf-8"))["index"]
    jobs = []  # (family, category, licence, licence_files_dir, files)
    for rec in idx:
        if rec["script"] != "hebrew" or not rec["safe_commercial"]:
            continue
        jobs.append((rec["family"], rec["category"], rec["licence"], src / rec["dir"],
                     [(p, x.get("style"), rec.get("licence_files") or []) for p, x in pick_files(rec, src)], rec.get("designer")))
    if personal and personal.exists():
        seen = {j[0].lower() for j in jobs}
        for p in sorted(list(personal.rglob("*.ttf")) + list(personal.rglob("*.otf"))):
            if "_needs-licence-check" in str(p) or "hebrew-fonts" in str(p):
                continue
            fam = p.stem.split("-")[0]
            if fam.lower() in seen:
                continue
            jobs.append((fam, "personal", "owner-personal", p.parent, [(p, "Regular", [])], "owner"))
    catalog, rejected = [], []
    for fam, cat, lic, ldir, files, designer in jobs:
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
            if cat == "personal":  # owner fonts: guess from weight/name
                c = "display" if r["weight"] >= 600 or "display" in fam.lower() else "sans"
            klass = classify(fam, c, r["weight"], r["name"] + " " + fam)
            if not klass:
                rejected.append({"family": fam, "file": p.name, "reason": f"category {c} (weight {r['weight']}) not used in reels"})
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
