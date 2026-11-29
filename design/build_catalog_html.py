"""Writes catalog/index.html from design/fonts.json + rendered cards in catalog/fonts/.
Open the file locally in a browser. Cards are rendered by render/scripts/catalog.mjs."""
import json, html
from pathlib import Path
R = Path(__file__).resolve().parent.parent
D = json.loads((R / "design/fonts.json").read_text())
cards = []
for f in D["fonts"]:
    if not (R / "catalog/fonts" / f"{f['id']}.jpg").exists():
        continue
    roles = " ".join(k for k, v in f["roles"].items() if v >= 2)
    meta = (f"<b>{html.escape(f['family'])}</b><span>{f['category']} · {', '.join(map(str, f['weights']))}</span>"
            f"<span>{'עברית + לטינית' if f['hebrew'] else 'לטינית בלבד'} · {f['license']} · סיכון גנריות: {f['slop_risk']}</span>"
            f"<span>זוגות: {', '.join(f['pair_with']) or '—'}</span><p>{html.escape(f['notes'])}</p>")
    cards.append(f'<figure data-roles="{roles}" data-script="{"he" if f["hebrew"] else "la"}" data-slop="{f["slop_risk"]}" data-cat="{f["category"].split("-")[0]}">'
                 f'<img loading="lazy" src="fonts/{f["id"]}.jpg" alt="{html.escape(f["family"])}"><figcaption>{meta}</figcaption></figure>')
excluded = "".join(f"<li><b>{html.escape(e['source'])}</b>: {html.escape(e['reason'])}</li>" for e in D["excluded"])
page = f"""<!doctype html><html lang="he" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>קטלוג גופנים</title><style>
:root{{--bg:#0F1214;--panel:#171B1E;--fg:#EEECE6;--muted:#8E989C;--line:#2A3135;--accent:#E8C547}}
body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif}}
header{{padding:28px max(16px,4vw) 8px}} h1{{margin:0 0 6px;font-size:28px}} header p{{color:var(--muted);margin:4px 0;max-width:80ch}}
.f{{display:flex;flex-wrap:wrap;gap:8px;padding:12px max(16px,4vw)}}
.f button{{background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:999px;padding:6px 14px;cursor:pointer;font:inherit}}
.f button[aria-pressed=true]{{border-color:var(--accent);color:var(--accent)}}
main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:18px;padding:12px max(16px,4vw) 40px}}
figure{{margin:0;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden}}
figure img{{width:100%;display:block}} figcaption{{padding:12px 14px;display:flex;flex-direction:column;gap:2px;font-size:14px}}
figcaption span{{color:var(--muted)}} figcaption p{{margin:6px 0 0}} figure[hidden]{{display:none}}
details{{padding:0 max(16px,4vw) 40px;color:var(--muted)}}
</style>
<header><h1>קטלוג גופנים · {len(cards)} משפחות</h1>
<p>כל כרטיס רונדר על ידי מנוע העריכה עצמו (Remotion). רק גופנים שהרישיון שלהם מאפשר רינדור בשרת, פלט מסחרי ושימוש במערכת AI. מקור: design/fonts.json.</p></header>
<div class="f" id="f">
<button data-k="all" aria-pressed="true">הכול</button><button data-k="roles:captions">כתוביות</button><button data-k="roles:headlines">כותרות</button><button data-k="roles:special">מיוחד</button>
<button data-k="script:he">עברית</button><button data-k="script:la">לטינית בלבד</button><button data-k="cat:serif">סריף</button><button data-k="cat:display">תצוגה</button><button data-k="slop:low">סיכון גנריות נמוך</button></div>
<main>{''.join(cards)}</main>
<details><summary>מה הוחרג ולמה</summary><ul>{excluded}</ul></details>
<script>
const bs=[...document.querySelectorAll('#f button')];
function show(fg,k,v){{if(k==='all')return true;if(k==='roles')return fg.dataset.roles.split(' ').includes(v);return fg.dataset[k]===v;}}
bs.forEach(b=>b.onclick=()=>{{bs.forEach(x=>x.setAttribute('aria-pressed',x===b));const [k,v]=b.dataset.k.split(':');
document.querySelectorAll('main figure').forEach(fg=>{{fg.hidden=!show(fg,k,v);}});}});
</script></html>"""
(R / "catalog/index.html").write_text(page, encoding="utf-8")
# Artifact variant (claude.ai page): no document skeleton of its own; single deliberate dark look.
import sys
if len(sys.argv) > 1:
    body = page.split("<title>", 1)[1]
    body = "<title>" + body.replace("</html>", "").replace("body{{", "body{{").replace(":root{", ":root{color-scheme:dark;", 1)
    body = body.replace("<header>", '<div dir="rtl" lang="he"><header>', 1).replace("<script>", "</div><script>", 1)
    Path(sys.argv[1]).write_text(body, encoding="utf-8")
print(len(cards), "cards ->", R / "catalog/index.html")
