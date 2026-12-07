"""Render the FONTS_MASTER specimen sheets (one PNG per class) with headless Chrome.

Chrome shapes Hebrew exactly like the reel renderer (also Chromium), so what you see here is
what lands in a reel: right-to-left order, finals, digits, punctuation, Latin.
usage: python scripts/assets/font_specimen.py <FONTS_MASTER>
"""
import json, subprocess, sys
from pathlib import Path

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
SAMPLE_HE = "הסיפור מתחיל עכשיו! 2026 · ₪99"
SAMPLE_MIX = "הקאט הבא: Fashion Week 2026?"
ALPHA = "אבגדהוזחטיכךלמםנןסעפףצץקרשת 0123456789 .,!?:-\"'()%"
NAMES = {"Display_Poster": "פוסטר / תצוגה", "Luxury_Serif": "סריף יוקרתי", "Bold_Modern": "מודרני עבה", "Handwritten_Accent": "כתב יד / הדגשה"}


def page(root, klass, fonts):
    css, rows = [], []
    for i, f in enumerate(fonts):
        url = (root / f["file"]).resolve().as_uri()
        css.append(f"@font-face{{font-family:'f{i}';src:url('{url}');}}")
        sample = SAMPLE_MIX if f["latin_ok"] else SAMPLE_HE
        tag = "" if f["latin_ok"] else "<span class=t>עברית בלבד</span>"
        rows.append(f"<div class=row><div class=lab>{f['family']} · {f['weight']}{tag}</div>"
                    f"<div class=big style=\"font-family:'f{i}'\">{sample}</div>"
                    f"<div class=small style=\"font-family:'f{i}'\">{ALPHA}</div></div>")
    h = 170 + 150 * len(fonts)
    doc = f"""<!doctype html><html lang=he dir=rtl><head><meta charset=utf-8><style>
{''.join(css)}
body{{margin:0;background:#0d0d0f;color:#f2efe8;font-family:Arial,sans-serif;padding:40px 56px;width:1488px}}
h1{{font-size:44px;margin:0 0 6px}} .sub{{color:#9a968e;font-size:20px;margin-bottom:26px}}
.row{{border-top:1px solid #2a2a2e;padding:14px 0 10px;height:122px;overflow:hidden}}
.lab{{font-size:16px;color:#c8a96a;direction:ltr;text-align:right}} .t{{color:#e07a5f;margin-inline-start:10px}}
.big{{font-size:52px;line-height:1.15;white-space:nowrap}} .small{{font-size:22px;color:#bdb8ae;white-space:nowrap}}
</style></head><body><h1>FONTS_MASTER · {NAMES[klass]} ({klass})</h1>
<div class=sub>{len(fonts)} פונטים · כל אחד עבר בדיקת תווים מלאה (עברית כולל סופיות, ספרות, פיסוק{', אנגלית' if all(f['latin_ok'] for f in fonts) else ''})</div>
{''.join(rows)}</body></html>"""
    html = root / "specimens" / f"{klass}.html"
    html.parent.mkdir(exist_ok=True)
    html.write_text(doc, encoding="utf-8")
    png = root / "specimens" / f"{klass}.png"
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--screenshot={png}",
                    f"--window-size=1600,{h}", "--virtual-time-budget=8000", "--allow-file-access-from-files",
                    html.as_uri()], check=True, capture_output=True, timeout=180)
    return png


def main():
    root = Path(sys.argv[1])
    cat = json.loads((root / "fonts_catalog.json").read_text(encoding="utf-8"))
    for klass in NAMES:
        fs = sorted([f for f in cat["fonts"] if f["class"] == klass], key=lambda f: (f["family"], f["weight"]))
        if fs:
            print(page(root, klass, fs))


if __name__ == "__main__":
    main()
