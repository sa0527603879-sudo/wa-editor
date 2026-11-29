"""Wikimedia Commons helpers: polite API access (User-Agent, retry on 429 with Retry-After,
one request at a time) and licence metadata per file."""
import json, time, urllib.error, urllib.parse, urllib.request

UA = "wa-editor-corpus/0.1 (licensed test corpus; https://github.com/sa0527603879-sudo/wa-editor)"
API = "https://commons.wikimedia.org/w/api.php"

def get(url: str, tries: int = 6, timeout: int = 120) -> bytes:
    delay = 5.0
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or i == tries - 1:
                raise
            ra = e.headers.get("Retry-After")
            time.sleep(float(ra) if ra and ra.isdigit() else delay)
            delay = min(delay * 2, 120)

def api(**params) -> dict:
    params.update(format="json", maxlag=5)
    return json.loads(get(API + "?" + urllib.parse.urlencode(params)))

def category_files(category: str, batch: int = 20):
    """Yield (title, imageinfo) for files in a category, with licence metadata."""
    cont = {}
    while True:
        d = api(action="query", generator="categorymembers", gcmtitle=category, gcmtype="file", gcmlimit=batch,
                prop="imageinfo", iiprop="size|mime|extmetadata|url",
                iiextmetadatafilter="LicenseShortName|LicenseUrl|Artist|Credit|AttributionRequired", **cont)
        for p in d.get("query", {}).get("pages", {}).values():
            yield p["title"], p["imageinfo"][0]
        if "continue" not in d:
            return
        cont = d["continue"]
        time.sleep(1.0)
