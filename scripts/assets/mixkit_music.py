"""Collect real, licence-checked music from Mixkit into MUSIC_MASTER.

Mixkit Stock Music Free License (read 2026-12-07, https://mixkit.co/license/#musicFree):
allowed - social media posts, YouTube, podcasts, online ads, commercial use, no credit;
not allowed - CDs/DVDs, TV & radio broadcast, video games, reselling the files as they are.
The files are never committed to git (redistribution as-is is not allowed).

usage: python scripts/assets/mixkit_music.py <out_dir> [--per 9]
"""
import html, json, re, sys, time, urllib.request
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
BASE = "https://mixkit.co/free-stock-music/"

# folder -> listing pages (genre / mood / tag) searched in order
FOLDERS = {
    "01_Luxury_Fashion_Runway": ["tag/fashion/", "tag/elegant/", "house/", "mood/sexy/", "tag/lounge/"],
    "02_Dark_Cinematic_Tech": ["tag/dark/", "mood/suspense/", "tag/technology/", "tag/trailer/", "mood/tense/"],
    "03_High_Energy_Hype": ["hip-hop/", "mood/energetic/", "tag/sport/", "edm/", "tag/party/"],
    "04_Emotional_Minimal": ["mood/emotional/", "instrument/piano/", "mood/sad/", "mood/inspiring/", "ambient/"],
    "05_Talking_Head_Clean_Bed": ["tag/corporate/", "lo-fi/", "tag/background/", "mood/relaxed/", "tag/vlog/"],
}
# a track must not carry any of these (vocals fight speech/captions; comedy/kids off-brand)
AVOID = {"vocal", "vocals", "voice", "singing", "children", "kids", "comedy", "funny", "christmas", "cartoon"}


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(2 + 2 * i)


def parse(page):
    t = page.decode("utf-8", "replace")
    out = []
    for blk in t.split('data-test-id="audio-player"')[1:]:
        m = re.search(r'preview-url-value="(https://assets\.mixkit\.co/music/(\d+)/\d+\.mp3)"', blk)
        if not m:
            continue
        title = re.search(r'item-grid-card__title">\s*(.*?)\s*</h2>', blk, re.S)
        by = re.search(r'music-preview__author">\s*by\s*(.*?)\s*</p>', blk, re.S)
        dur = re.search(r'data-test-id="duration"[^>]*>\s*([\d:]+)', blk)
        links = re.findall(r'meta-links__link"[^>]*href="/free-stock-music/([^"]+)/"', blk)
        out.append({
            "mixkit_id": int(m.group(2)), "url": m.group(1),
            "title": html.unescape(title.group(1)).strip() if title else "",
            "artist": html.unescape(by.group(1)).strip() if by else "",
            "listed_duration": dur.group(1) if dur else "",
            "tags": [l.split("/")[-1] for l in links],
            "page": "https://mixkit.co/free-stock-music/" ,
        })
    return out


def main():
    out = Path(sys.argv[1]); per = int(sys.argv[sys.argv.index("--per") + 1]) if "--per" in sys.argv else 9
    out.mkdir(parents=True, exist_ok=True)
    seen, manifest = set(), []
    for folder, pages in FOLDERS.items():
        picked = []
        for p in pages:
            if len(picked) >= per:
                break
            try:
                items = parse(get(BASE + p))
            except Exception as e:  # noqa: BLE001
                print("page failed", p, e); continue
            for it in items:
                if len(picked) >= per:
                    break
                if it["mixkit_id"] in seen or AVOID & {x.lower() for x in it["tags"]}:
                    continue
                if any(w in it["title"].lower() for w in AVOID):
                    continue
                it["listing"] = BASE + p
                picked.append(it); seen.add(it["mixkit_id"])
        d = out / folder; d.mkdir(exist_ok=True)
        for it in picked:
            safe = re.sub(r"[^A-Za-z0-9]+", "_", it["title"]).strip("_")[:40]
            fn = f"mixkit_{it['mixkit_id']}_{safe}.mp3"
            f = d / fn
            if not f.exists():
                f.write_bytes(get(it["url"]))
            it.update(folder=folder, file=f"{folder}/{fn}", bytes=f.stat().st_size,
                      source="Mixkit", license="Mixkit Stock Music Free License",
                      license_url="https://mixkit.co/license/#musicFree")
            manifest.append(it)
            print(folder, it["mixkit_id"], it["title"], "-", it["artist"], it["listed_duration"])
    (out / "sources.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print("total", len(manifest))


if __name__ == "__main__":
    main()
