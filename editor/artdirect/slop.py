"""Anti-AI-slop validator: machine-checkable rules from docs/v2/ART_DIRECTION.md, run on a timeline
before rendering. Returns a list of violations (rule, detail, where). Empty list = pass."""

def check(tl: dict) -> list[dict]:
    v, T = [], tl["tokens"]
    # Families the viewer actually sees: Hebrew text uses the main family (+ Latin partner for mixed runs);
    # other languages use the Latin partner. Display voices: at most 2; a utility label voice may be a third.
    he = tl.get("lang") == "he"
    eff = lambda ty: ({ty["family"], ty.get("latin_family") or ty["family"]} if he else {ty.get("latin_family") or ty["family"]})
    voice = set().union(*(eff(T["type"][r]) for r in T["type"] if r != "label"))
    limit = 4 if he else 2  # Hebrew pairs each voice with a Latin partner
    if len(voice) > limit:
        v.append(dict(rule="max-families", detail=f"{len(voice)} display families: {sorted(voice)}"))
    weights = {T["type"][r]["weight"] for r in T["type"]}
    if len(weights) > 3:
        v.append(dict(rule="max-weights", detail=sorted(weights)))
    dur = tl["duration"]
    for c in tl.get("captions", []):
        n = len(c["words"])
        lines = c.get("lines", 1)
        if n > T["type"]["caption"]["max_words_per_line"] * T["type"]["caption"]["max_lines"]:
            v.append(dict(rule="caption-too-long", detail=f"{n} words", where=c["s"]))
        if c["e"] - c["s"] < 0.35:
            v.append(dict(rule="caption-flash", detail=f"{c['e'] - c['s']:.2f}s on screen", where=c["s"]))
    zooms = [k for clip in tl.get("clips", []) for k in clip.get("punch", [])]
    zp = T["motion"]["zoom"]
    if zooms and not zp.get("allowed"):
        v.append(dict(rule="zoom-not-in-language", detail=len(zooms)))
    elif zooms and len(zooms) > max(1, dur / zp.get("per_seconds", 10)):
        v.append(dict(rule="zoom-overuse", detail=f"{len(zooms)} punch-ins in {dur:.0f}s"))
    designed = [x for x in tl.get("transitions", []) if x.get("type") != "cut"]
    if len(designed) > T["transitions"]["designed_max_per_minute"] * max(1, dur / 60):
        v.append(dict(rule="transition-overuse", detail=len(designed)))
    for t in tl.get("titles", []):
        if len(t["text"].split()) > 9:
            v.append(dict(rule="title-too-long", detail=t["text"], where=t["s"]))
    return v
