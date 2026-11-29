"""Validates / sanitises a Timeline v3 JSON from the Director. Raises ValueError with all problems (fed back to the Director)."""
LAYER_TYPES = {"video", "collage", "text", "shape", "color", "image"}
MASKS = {"star", "circle", "slash", "wipe", "slats", "hslats"}
def check(T, dur):
    P = []
    for k in ("fps", "width", "height", "duration", "layers"):
        if k not in T: P.append(f"missing {k}")
    if P: raise ValueError("; ".join(P))
    T["fps"], T["width"], T["height"], T["duration"] = 30, 720, 1280, dur
    T.setdefault("overlays", []); T.setdefault("audio", [])
    for grp in ("layers", "overlays"):
        for i, L in enumerate(T[grp]):
            n = f"{grp}[{i}]"
            if L.get("type") not in LAYER_TYPES: P.append(f"{n}: bad type {L.get('type')}"); continue
            if not (0 <= L.get("start", -1) < L.get("end", -1) <= dur + 0.01): P.append(f"{n}: bad start/end")
            if L["type"] in ("video", "collage"):
                if L.get("src") != "media/raw.mp4": P.append(f"{n}: src must be media/raw.mp4")
                L["muted"] = True
            if L["type"] == "video" and grp == "layers" and abs(L.get("srcStart", L["start"]) - L["start"]) > 0.05:
                P.append(f"{n}: video srcStart must equal start (lip-sync with the dedicated audio track)")
            m = L.get("mask")
            if m and m.get("type") not in MASKS: P.append(f"{n}: bad mask {m.get('type')}")
            if L["type"] == "text":
                if not L.get("text"): P.append(f"{n}: empty text")
                if not (28 <= L.get("size", 96) <= 160): P.append(f"{n}: size 28..160")
    cover = [0.0] * int(dur * 10 + 1)
    for L in T["layers"]:
        if L["type"] == "video" and not L.get("mask"):
            pass
        if L["type"] in ("video", "collage"):
            for k in range(int(L["start"] * 10), min(len(cover), int(L["end"] * 10))): cover[k] = 1
    holes = [k / 10 for k, c in enumerate(cover[:int(dur * 10)]) if not c]
    if holes: P.append(f"no full-frame video layer at t={holes[0]:.1f}..{holes[-1]:.1f}s (black frames)")
    a = T["audio"]
    if not any(x.get("src") == "media/raw.mp4" for x in a): a.insert(0, {"src": "media/raw.mp4", "start": 0, "end": dur, "srcStart": 0, "volume": 1.0})
    for x in a:
        if x.get("src") not in ("media/raw.mp4", "media/music.mp3", "media/whoosh.mp3", "media/hit1.mp3", "media/hit2.mp3"): P.append(f"audio src {x.get('src')}")
        x.setdefault("start", 0); x.setdefault("end", dur)
    if P: raise ValueError("; ".join(P[:12]))
    return T
