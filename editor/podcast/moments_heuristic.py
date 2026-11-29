"""Baseline moment miner (no LLM): candidate windows that start and end on sentence boundaries,
scored on hook strength, self-containedness, energy and ASR confidence. It exists to be beaten:
the LLM miner is compared against it on the same index."""
import re

HOOK_EN = re.compile(r"\b(why|how|what if|never|nobody|the problem|the secret|turns out|actually|but here|imagine|we found|it was|i realized|the reason)\b", re.I)
HOOK_HE = re.compile(r"(למה|איך|מה אם|אף פעם|אף אחד|הבעיה|הסוד|מסתבר|בעצם|תדמיינו|גילינו|הבנתי|הסיבה)")
DANGLING_EN = re.compile(r"^(and|so|but|because|which|that|this|it|they|he|she|also|then)\b", re.I)
DANGLING_HE = re.compile(r"^(ו|אז|אבל|כי|ש|זה|הוא|היא|הם|גם)")

def sentences(idx: dict) -> list[dict]:
    """Split ASR words into sentences on terminal punctuation or long pauses."""
    W = idx["asr"]["words"]; out, cur = [], []
    for i, w in enumerate(W):
        cur.append(i)
        gap = W[i + 1]["s"] - w["e"] if i + 1 < len(W) else 9
        if re.search(r"[.?!]$", w["w"]) or gap > 0.9:
            out.append(dict(i0=cur[0], i1=cur[-1] + 1, s=W[cur[0]]["s"], e=W[cur[-1]]["e"], text=" ".join(W[j]["w"] for j in cur)))
            cur = []
    return out

def score_window(idx, sents, a, b, lang):
    hook_re, dang_re = (HOOK_HE, DANGLING_HE) if lang == "he" else (HOOK_EN, DANGLING_EN)
    first = sents[a]["text"]; text = " ".join(s["text"] for s in sents[a:b + 1])
    W = idx["asr"]["words"][sents[a]["i0"]:sents[b]["i1"]]
    dur = sents[b]["e"] - sents[a]["s"]
    s = 0.0
    s += 2.0 if hook_re.search(first) else 0.0
    s += 1.0 if "?" in first else 0.0
    s += 0.8 if re.search(r"\d", first) else 0.0
    s -= 2.5 if dang_re.search(first.strip()) else 0.0
    s += min(1.5, len(hook_re.findall(text)) * 0.3)
    wps = len(W) / max(dur, 1); s += 0.6 if 2.2 <= wps <= 3.6 else -0.4
    s += 2.0 * (sum(w["p"] for w in W) / max(len(W), 1) - 0.8)
    curve = idx.get("audio", {}).get("short_term_1s") or []
    seg = curve[int(sents[a]["s"]):int(sents[b]["e"])]
    if seg:
        import statistics
        s += min(1.0, statistics.pstdev(seg) / 4)  # vocal energy variation = liveliness
    return round(s, 3)

def mine(idx: dict, lang: str, n: int = 6, min_s: float = 22, max_s: float = 55) -> list[dict]:
    S = sentences(idx); cands = []
    for a in range(len(S)):
        for b in range(a, len(S)):
            d = S[b]["e"] - S[a]["s"]
            if d > max_s: break
            if d >= min_s:
                cands.append(dict(a=a, b=b, s=S[a]["s"], e=S[b]["e"], score=score_window(idx, S, a, b, lang)))
    cands.sort(key=lambda c: -c["score"]); chosen = []
    for c in cands:  # non-overlapping, spread across the episode
        if all(c["e"] <= x["s"] - 20 or c["s"] >= x["e"] + 20 for x in chosen):
            chosen.append(c)
        if len(chosen) == n: break
    for c in chosen:
        c["hook_text"] = S[c["a"]]["text"]; c["text"] = " ".join(x["text"] for x in S[c["a"]:c["b"] + 1])
        c["i0"], c["i1"] = S[c["a"]]["i0"], S[c["b"]]["i1"]
    return sorted(chosen, key=lambda c: c["s"])
