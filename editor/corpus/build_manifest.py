"""Builds editor/corpus/manifest.json: the licensed test corpus (source, licence, attribution per item).
Licence facts are read from the source APIs where they expose them (Commons extmetadata); CCC and Blender
licences are recorded from their published terms (see notes). Run once; downloads happen in fetch.py."""
import json, urllib.request
from pathlib import Path
from editor.corpus.commons import category_files

HE_TOPICS = ["Shavuot", "Hanukkah", "Tel Aviv", "Dead Sea", "Jerusalem", "Arik Einstein", "Japan", "India",
             "Israeli Nobel laureates", "Jewish Holidays", "Sukot", "Purim", "Rosh Hashana", "Druze"]
items = []
for title, ii in category_files("Category:Wikimedia Israel - Channel 2 videos"):
    name = title[5:]
    if not any(t in name for t in HE_TOPICS):
        continue
    m = ii.get("extmetadata", {})
    lic = m.get("LicenseShortName", {}).get("value", "")
    assert lic.startswith("CC BY"), (name, lic)
    slug = "he-ch2-" + name.split("-", 1)[1].strip().rsplit(".", 1)[0].lower().replace(" ", "-")
    items.append(dict(id=slug, kind="hebrew-explainer", lang="he", url=ii["url"], page=ii["descriptionurl"],
                      license=lic, license_url=m.get("LicenseUrl", {}).get("value", ""),
                      attribution=f"Channel 2 News / Wikimedia Israel, {lic}, via Wikimedia Commons",
                      duration=round(ii.get("duration", 0), 1), size=f"{ii['width']}x{ii['height']}"))

CCC = {"716710bb": "en-38c3-beesat", "86cc5d3d": "en-38c3-3ds-emulation"}  # slides-only talks give little to reframe
conf = json.load(urllib.request.urlopen("https://api.media.ccc.de/public/conferences/38c3", timeout=60))
for e in conf["events"]:
    g = e["guid"][:8]
    if g not in CCC:
        continue
    d = json.load(urllib.request.urlopen(e["url"], timeout=60))
    rec = next(r for r in d["recordings"] if r["mime_type"] == "video/mp4" and r["folder"] == "h264-hd" and r["language"] == "eng")
    items.append(dict(id=CCC[g], kind="long-talk", lang="en", url=rec["recording_url"].replace("https://cdn.media.ccc.de/", "https://ftp.fau.de/cdn.media.ccc.de/"), page=d["frontend_link"],
                      license="CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
                      license_note="38C3 recordings are published CC BY 4.0 (recording only; slides/performances may differ)",
                      attribution=f"\"{d['title']}\" by {', '.join(d['persons'])}, 38C3 / media.ccc.de, CC BY 4.0",
                      duration=rec["length"], size=f"{rec['width']}x{rec['height']}"))

items.append(dict(id="en-blender-tears-of-steel", kind="cinematic", lang="en",
                  url="https://download.blender.org/demo/movies/ToS/tears_of_steel_720p.mov",
                  page="https://mango.blender.org/", license="CC BY 3.0",
                  license_url="https://creativecommons.org/licenses/by/3.0/",
                  license_note="Film CC BY 3.0; separate soundtrack files are CC BY-ND (not used separately)",
                  attribution="Tears of Steel (CC) Blender Foundation | mango.blender.org", duration=734, size="1280x534"))
Path(__file__).with_name("manifest.json").write_text(json.dumps({"version": 1, "items": items}, ensure_ascii=False, indent=1))
print(len(items), "items:", ", ".join(i["id"] for i in items))
