import json, sys
from editor.reel.build import build
from editor.artdirect import slop
idx = json.load(open("data/index/en-38c3-beesat.json")); m = json.load(open("data/index/en-38c3-beesat.moments_heuristic.json"))[int(sys.argv[1])]
meta = dict(speaker="PistonMiner", role="38C3 · Hacking yourself a satellite", series="BEESAT-1")
for lang in ["luxury-minimal", "viral-bold", "cinematic"]:
    tl = build(idx, m, "en-38c3-beesat.mp4", "en", lang, meta=meta, src_path="data/corpus/en-38c3-beesat.mp4")
    json.dump(tl, open(f"/tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/{lang}.json", "w")); print(lang, [c["layout"] for c in tl["clips"]], slop.check(tl))
