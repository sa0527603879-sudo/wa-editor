"""catalog/capabilities.html: the Director's toolbox as a person sees it - grouped by meaning, with a preview
rendered by the engine for every card that has one. Previews: catalog/capabilities/<id>.jpg.
Usage: python3 design/build_capabilities_html.py <lab_dir> <styles_dir>"""
import html, json, sys
from pathlib import Path
import cv2

R = Path(__file__).resolve().parent.parent
LAB, STY = Path(sys.argv[1]), Path(sys.argv[2])
cards = json.loads((R / "design/capabilities.json").read_text())["cards"]
out = R / "catalog/capabilities"; out.mkdir(parents=True, exist_ok=True)

def preview(c):
    p = c.get("preview")
    if not p:
        return None
    src = None
    if p.startswith("effects/"): src = LAB / "fx_all" / (p.split("/", 1)[1] + ".png")
    elif p.startswith("gl/"): src = LAB / "gl_all" / (p.split("/", 1)[1] + ".png")
    elif p.startswith("styles/"): src = STY / (p.split("/", 1)[1] + ".still.png")
    elif p.startswith("audio/"): src = STY.parent / "he1" / "sheet2.jpg"
    if not src or not src.exists():
        return None
    im = cv2.imread(str(src))
    if p.startswith("audio/"):
        im = im[:, im.shape[1] // 6: im.shape[1] // 3]
    h = 360; im = cv2.resize(im, (int(im.shape[1] * h / im.shape[0]), h))
    cv2.imwrite(str(out / f"{c['id']}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return f"capabilities/{c['id']}.jpg"

KIND_HE = {"look": "מראה וגריידינג", "texture": "טקסטורה", "optics": "אופטיקה ואפקטי אור", "camera": "תנועת מצלמה", "layout": "קומפוזיציה ופריסה",
           "caption": "כתוביות", "title": "כותרות והוקים", "overlay": "שכבות מידע", "transition": "מעברים"}
STATUS_HE = {"in-engine": "במנוע", "verified": "מרונדר, טרם חובר", "planned": "מתוכנן"}
sections = []
for kind, label in KIND_HE.items():
    items = []
    for c in [c for c in cards if c["kind"] == kind]:
        img = preview(c)
        dots = "●" * c["intensity"] + "○" * (3 - c["intensity"])
        items.append(f"""<article class="card {c['status']}" data-int="{c['intensity']}" data-feel="{' '.join(c['feel'])}">
  {'<img loading="lazy" src="' + img + '" alt="">' if img else '<div class="noimg">אין תצוגה עדיין</div>'}
  <div class="body"><h3>{html.escape(c['name'])}</h3><p class="says">{html.escape(c['says'])}</p>
  <p class="meta"><span title="עוצמה">{dots}</span> · {html.escape(', '.join(c['feel'][:3]))}</p>
  <p class="fit"><b>מתאים:</b> {html.escape(', '.join(c['fit'][:3]))}{'<br><b>להימנע:</b> ' + html.escape(', '.join(c['avoid'][:2])) if c['avoid'] else ''}</p>
  <p class="how" dir="ltr">{html.escape(c['how'])}{' · ' + html.escape(c['source']) if c.get('source') else ''}</p>
  <span class="st">{STATUS_HE[c['status']]}</span></div></article>""")
    sections.append(f"<section><h2>{label}</h2><div class='grid'>{''.join(items)}</div></section>")

page = f"""<!doctype html><html lang="he" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ארגז הכלים של הבמאי</title><style>
:root{{--bg:#0F1214;--panel:#171B1E;--fg:#EEECE6;--muted:#8E989C;--line:#2A3135;--accent:#E8C547}}
body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif}}
header,section{{padding:0 max(16px,4vw)}} header{{padding-top:28px}} h1{{margin:0 0 4px;font-size:26px}} header p{{color:var(--muted);max-width:80ch;margin:4px 0}}
h2{{font-size:19px;margin:30px 0 12px;border-bottom:1px solid var(--line);padding-bottom:8px}}
.f{{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}} .f button{{background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:999px;padding:5px 13px;cursor:pointer;font:inherit}}
.f button[aria-pressed=true]{{border-color:var(--accent);color:var(--accent)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden;display:flex;flex-direction:column}}
.card img{{width:100%;height:220px;object-fit:cover;display:block}} .noimg{{height:220px;display:grid;place-items:center;color:var(--muted);background:#121517}}
.body{{padding:10px 12px 12px;position:relative;flex:1}} h3{{margin:0 0 4px;font-size:16px}} .says{{margin:0 0 6px;font-style:italic}}
.meta,.fit{{margin:0 0 6px;color:var(--muted);font-size:13px}} .how{{margin:0;font:12px ui-monospace,monospace;color:#9fb0b5;text-align:left}}
.st{{position:absolute;top:10px;left:12px;font-size:11px;color:var(--muted)}} .planned{{opacity:.72}} .card[hidden]{{display:none}}
</style><header><h1>ארגז הכלים של הבמאי</h1>
<p>הכלים מסודרים לפי מה שהם אומרים, לא לפי שם הספרייה. לכל כרטיס: תחושה, עוצמה (○ רגוע עד ●●● רועש), למה הוא מתאים וממה להימנע. התמונות רונדרו במנוע עצמו.</p>
<div class="f" id="f"><button data-k="all" aria-pressed="true">הכול</button><button data-k="premium">יוקרתי</button><button data-k="viral">ויראלי</button><button data-k="cinematic">קולנועי</button>
<button data-i="0">עוצמה 0</button><button data-i="1">1</button><button data-i="2">2</button><button data-i="3">3</button></div></header>
{''.join(sections)}
<script>
const G={{premium:["premium","calm","editorial"],viral:["viral","energetic","bold","social"],cinematic:["cinematic","dramatic","nostalgic","moody"]}};
document.querySelectorAll('#f button').forEach(b=>b.onclick=()=>{{document.querySelectorAll('#f button').forEach(x=>x.setAttribute('aria-pressed',x===b));
document.querySelectorAll('.card').forEach(c=>{{const f=c.dataset.feel.split(' ');let ok=true;
if(b.dataset.k&&b.dataset.k!=='all')ok=G[b.dataset.k].some(x=>f.includes(x))||f.includes('all');if(b.dataset.i)ok=c.dataset.int===b.dataset.i;c.hidden=!ok;}});}});
</script></html>"""
(R / "catalog/capabilities.html").write_text(page, encoding="utf-8")
print(sum(1 for c in cards if (out / f"{c['id']}.jpg").exists()), "/", len(cards), "cards with previews")
