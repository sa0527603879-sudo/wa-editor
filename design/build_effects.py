"""Builds design/effects.json (capability cards for the Director) and catalog/effects/*.jpg contact sheets
from the lab batch results. Every entry records whether it actually rendered in our renderer.
Usage: python3 design/build_effects.py <lab_dir>   (lab_dir has fx_all/ and gl_all/ with results.json + PNGs)"""
import json, sys
from pathlib import Path
import cv2, numpy as np
R = Path(__file__).resolve().parent.parent; LAB = Path(sys.argv[1])

# Art-direction notes for the effects worth exposing first. role: grade | texture | optics | stylize | distort | generator
CURATED = {
 "lut": ("grade", 0, "Film look from a .cube LUT. The main grading tool."), "curves": ("grade", 0, "Tone curve: contrast shaping, matte blacks."),
 "color-correction": ("grade", 0, "Lift/gamma/gain style correction."), "white-balance": ("grade", 0, "Fix or stylise temperature and tint."),
 "levels": ("grade", 0, "Black/white point."), "exposure": ("grade", 0, "Exposure correction."), "vibrance": ("grade", 0, "Saturation that protects skin."),
 "shadows-highlights": ("grade", 0, "Recover shadows, tame highlights."), "vignette": ("optics", 0, "Subtle focus on the subject; keep under 0.3."),
 "noise": ("texture", 1, "Film grain: glue for graded footage; animate it."), "paper": ("texture", 1, "Paper texture for title cards."),
 "speckle": ("texture", 1, "Dust/speckle for archival feel."), "scanlines": ("texture", 2, "CRT/tech feel; brief accents only."),
 "glow": ("optics", 1, "Bloom on highlights or text; cheap when strong."), "lens-blur": ("optics", 1, "Depth-of-field look; background plates behind titles."),
 "linear-progressive-blur": ("optics", 1, "Tilt-shift style gradient blur; great under captions instead of a dark scrim."),
 "radial-progressive-blur": ("optics", 1, "Draws the eye to the centre."), "region-blur": ("optics", 0, "Blur a region (privacy, backing for text)."),
 "zoom-blur": ("optics", 2, "Impact on punch-ins and beat hits; 3-6 frames."), "chromatic-aberration": ("optics", 2, "Lens fringing for impact frames; never constant."),
 "light-leak": ("optics", 2, "Organic warm leak on transitions or beat changes."), "film-burn": ("optics", 2, "Film burn for scene changes in nostalgic pieces."),
 "duotone": ("stylize", 2, "Two-colour treatment for title cards and B-roll in a brand palette."), "halftone": ("stylize", 3, "Print/pop-art look for stills and punch words."),
 "grayscale": ("stylize", 1, "B&W for flashbacks, quotes, contrast with colour."), "thermal-vision": ("stylize", 3, "Novelty; explicit briefs only."),
 "tint": ("stylize", 1, "Colour wash for B-roll consistency."), "pixelate": ("stylize", 2, "Censor/reveal gag; pixel-dissolve entrances."),
 "turbulent-displace": ("distort", 3, "Liquid distortion on titles or transitions."), "wave": ("distort", 3, "Wave warp; dreamy or underwater."),
 "barrel-distortion": ("distort", 2, "Lens bulge for comic emphasis."), "fisheye": ("distort", 3, "Action-cam look; brief."), "corner-pin": ("distort", 1, "Place footage on a plane (screens, 3D cards)."),
 "shatter": ("distort", 3, "Glass shatter reveal; one big moment at most."), "page-turn": ("distort", 2, "Page turn between chapters."),
 "sphere": ("distort", 3, "Wrap on a sphere; novelty."), "cylinder": ("distort", 3, "Wrap on a cylinder; novelty."), "mirror": ("distort", 2, "Symmetry for music-driven pieces."),
 "drop-shadow": ("optics", 0, "Separates cut-out subjects and cards from the background."), "outline": ("stylize", 2, "Sticker outline around cut-out subjects."),
 "long-shadows": ("stylize", 2, "Graphic long shadow on type."), "shine": ("optics", 2, "Light sweep across a logo or title."),
}
def sheet(keys, src_dir, out, cols=8, size=(216, 288)):
    tiles = []
    for k in keys:
        im = cv2.imread(str(src_dir / f"{k}.png"))
        if im is None: continue
        im = cv2.resize(im, size); cv2.rectangle(im, (0, 0), (size[0], 22), (0, 0, 0), -1)
        cv2.putText(im, k[:26], (5, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA); tiles.append(im)
    tiles += [np.zeros_like(tiles[0])] * ((-len(tiles)) % cols)
    cv2.imwrite(str(out), np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]), [cv2.IMWRITE_JPEG_QUALITY, 80])

def status(dir_, ref=None):
    out = {}
    for r in json.loads((dir_ / "results.json").read_text()):
        im = cv2.imread(str(dir_ / f"{r['key']}.png")) if r["ok"] else None
        st = "error" if not r["ok"] else "blank" if im is None or im.std() < 3 else "ok"
        if st == "ok" and ref is not None and im.shape == ref.shape and np.abs(im.astype(int) - ref.astype(int)).mean() < 0.5: st = "no-visible-change"
        out[r["key"]] = dict(status=st, **({"error": r["error"]} if not r["ok"] else {}))
    return out

(R / "catalog/effects").mkdir(parents=True, exist_ok=True)
fx = status(LAB / "fx_all"); effects = []
for k, v in sorted(fx.items()):
    role, intensity, note = CURATED.get(k, ("uncurated", None, ""))
    effects.append(dict(id=k, kind="effect", lib="@remotion/effects", licence="Remotion licence (free for individuals)", role=role, min_intensity=intensity,
                        note=note, curated=k in CURATED, **v, needs_params=v.get("error", "").startswith('"') or None))
ok = [e["id"] for e in effects if e["status"] == "ok"]
for i in range(0, len(ok), 32): sheet(ok[i:i + 32], LAB / "fx_all", R / f"catalog/effects/effects-{i // 32 + 1}.jpg")
transitions = []
if (LAB / "gl_all/results.json").exists():
    gl = {t["name"]: t for t in json.load(open(R / "render/node_modules/gl-transitions/gl-transitions.json"))}
    a = cv2.resize(cv2.imread(str(R / "render/public/lab/a.jpg")), (540, 720)); st = status(LAB / "gl_all")
    for k, v in sorted(st.items()):
        transitions.append(dict(id=k, kind="transition", lib="gl-transitions", licence=gl[k]["license"], author=gl[k]["author"], params=list((gl[k].get("paramsTypes") or {}).keys()), **v))
    okt = [t["id"] for t in transitions if t["status"] == "ok"]
    for i in range(0, len(okt), 48): sheet(okt[i:i + 48], LAB / "gl_all", R / f"catalog/effects/gl-transitions-{i // 48 + 1}.jpg")
json.dump(dict(version=1, renderer="Remotion 4.0.547, headless Chrome gl=angle-egl", effects=effects, transitions=transitions), open(R / "design/effects.json", "w"), indent=1)
c = lambda xs: {s: sum(1 for x in xs if x["status"] == s) for s in sorted({x["status"] for x in xs})}
print("effects", c(effects), "| curated ok:", sum(1 for e in effects if e["curated"] and e["status"] == "ok"), "| transitions", c(transitions))
