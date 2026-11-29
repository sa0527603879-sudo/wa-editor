"""Expands the Director's compact captions/keywords (word indexes) into text overlays using the verified transcript."""
def apply(T, obj, asr):
    O = T.setdefault("overlays", [])
    cap = obj.get("captions") or {}
    st = dict(size=64, top=1000, weight=800, stroke=3, color="#FFFFFF", hlColor="#FFD400", stagger=0.07, wordDur=0.2); st.update(cap.get("style", {}))
    hl = set(cap.get("highlight_idx", [])); skip = cap.get("skip", []); groups = cap.get("groups", [])
    for gi, (a, b) in enumerate(groups):
        a = max(0, a); b = min(len(asr) - 1, b)
        s = asr[a]["s"]; nxt = asr[groups[gi + 1][0]]["s"] if gi + 1 < len(groups) else asr[b]["e"] + 0.3
        e = min(nxt - 0.02, T["duration"])
        if any(k0 <= s < k1 for k0, k1 in skip): continue
        words = [asr[i]["w"] for i in range(a, b + 1)]
        O.append(dict(type="text", start=round(s, 2), end=round(max(e, s + 0.2), 2), text=" ".join(words),
                      highlight=[asr[i]["w"] for i in range(a, b + 1) if i in hl], **st))
    for k in obj.get("keywords", []):
        w = asr[k["idx"]]; s = w["s"]
        O.append(dict(type="text", start=round(s, 2), end=round(k.get("until", s + 1.5), 2), text=w["w"], size=k.get("size", 110), top=k.get("top", 350),
                      color=k.get("color", "#FFD400"), stagger=0, wordDur=0.3, stroke=4, weight=900))
    return T
