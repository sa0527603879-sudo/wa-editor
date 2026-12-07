"""Static instances of variable Hebrew fonts (Heebo, Rubik, Assistant, ...) for FONTS_MASTER.

The reel engine needs real heavy faces (700-900). Variable files report their default instance
(often 100-300) and Chrome/PIL measure them inconsistently, so each wanted weight becomes its own
static TTF. OFL allows this (modified versions keep the OFL; none of these families has a Reserved Font Name).
usage: python scripts/assets/font_instances.py <dir with variable fonts> <out dir>
"""
import shutil, sys
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

NAMES = {100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold", 900: "Black"}
SERIF = ("serif", "frank", "david")


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    made = 0
    for p in sorted(src.rglob("*.ttf")):
        if "italic" in p.name.lower() or "[" not in p.name:
            continue
        f = TTFont(str(p))
        if "fvar" not in f or ord("א") not in (f.getBestCmap() or {}):
            continue
        axes = {a.axisTag: a for a in f["fvar"].axes}
        if "wght" not in axes:
            continue
        fam = f["name"].getDebugName(16) or f["name"].getDebugName(1)
        lo, hi = axes["wght"].minValue, axes["wght"].maxValue
        want = (400, 700, 900) if any(s in fam.lower() for s in SERIF) else (700, 800, 900)
        ws = sorted({int(min(hi, max(lo, w))) for w in want})
        for w in ws:
            g = instancer.instantiateVariableFont(TTFont(str(p)), {"wght": w, **{t: axes[t].defaultValue for t in axes if t != "wght"}})
            style = NAMES.get(w, str(w))
            nm = g["name"]
            for rec in list(nm.names):
                if rec.nameID in (16, 17, 25):
                    nm.removeNames(nameID=rec.nameID)
            nm.setName(fam, 16, 3, 1, 0x409); nm.setName(style, 17, 3, 1, 0x409)
            nm.setName(f"{fam} {style}" if style != "Regular" else fam, 1, 3, 1, 0x409)
            nm.setName("Regular", 2, 3, 1, 0x409)
            nm.setName(f"{fam.replace(' ', '')}-{style}", 6, 3, 1, 0x409)
            g["OS/2"].usWeightClass = w
            d = out / fam.replace(" ", "_"); d.mkdir(parents=True, exist_ok=True)
            g.save(str(d / f"{fam.replace(' ', '')}-{style}.ttf")); made += 1
            for lic in p.parent.glob("OFL*.txt"):
                shutil.copy2(lic, d / lic.name)
        print(fam, ws)
    print("instances", made)


if __name__ == "__main__":
    main()
