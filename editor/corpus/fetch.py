"""Downloads the corpus in manifest.json into data/corpus/<id>.<ext>, one file at a time (Commons
throttles parallel requests), resumable, and writes data/corpus/index.json with sha256 + probe.
Usage: python3 -m editor.corpus.fetch [id ...]"""
import hashlib, json, subprocess, sys, time, urllib.request
from pathlib import Path
from editor.corpus.commons import UA

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "corpus"

def download(url: str, dest: Path):
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(6):
        try:
            have = tmp.stat().st_size if tmp.exists() else 0
            req = urllib.request.Request(url, headers={"User-Agent": UA, **({"Range": f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "ab" if have and r.status == 206 else "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            tmp.rename(dest); return
        except Exception as e:  # 429 / dropped connection: back off (honour Retry-After) and resume
            ra = getattr(e, "headers", None) and e.headers.get("Retry-After")
            wait = min(int(ra), 900) + 5 if ra and ra.isdigit() else 10 * (attempt + 1); print(f"  retry {attempt + 1} in {wait}s: {str(e)[:80]}", flush=True); time.sleep(wait)
    raise RuntimeError(f"download failed: {url}")

def main(only):
    OUT.mkdir(parents=True, exist_ok=True)
    items = json.loads((Path(__file__).with_name("manifest.json")).read_text())["items"]
    idx_path = OUT / "index.json"
    index = json.loads(idx_path.read_text()) if idx_path.exists() else {}
    # non-Commons first: Commons file servers rate-limit hard (HTTP 429) and must not block the rest
    items.sort(key=lambda it: "wikimedia.org" in it["url"])
    failed = []
    for it in items:
        if only and it["id"] not in only:
            continue
        ext = it["url"].rsplit(".", 1)[-1].split("?")[0]
        dest = OUT / f"{it['id']}.{ext}"
        if not dest.exists():
            print("get", it["id"], flush=True)
            try:
                download(it["url"], dest); time.sleep(2)
            except RuntimeError as e:
                failed.append(it["id"]); print("  FAILED", it["id"], flush=True); continue
        if it["id"] not in index:
            h = hashlib.sha256(dest.read_bytes()).hexdigest()
            pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(dest)],
                                           capture_output=True, text=True).stdout)
            index[it["id"]] = dict(file=dest.name, sha256=h, duration=float(pr["format"]["duration"]),
                                   streams=[s["codec_type"] for s in pr["streams"]])
            idx_path.write_text(json.dumps(index, indent=1))
    print("corpus:", len(index), "files in", OUT, "| failed:", failed)

if __name__ == "__main__":
    main(set(sys.argv[1:]))
