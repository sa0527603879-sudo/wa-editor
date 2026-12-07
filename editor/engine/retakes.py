"""Duplicate takes and false starts.

A speaker who restarts a sentence leaves two shapes in the transcript:
  1. the same phrase twice in a row ("ולאחר מכן, ולאחר מכן,")        -> keep the last take
  2. a run of short connector-only phrases ("ולאחר מכן, ... ובסוף,") -> keep the last connector
Phrases are split on pauses >= `gap` seconds. Returns the source intervals to remove.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

CONNECTORS = {"he": {"ולאחר", "מכן", "ואז", "ובסוף", "אחר", "כך", "וגם", "ועכשיו", "אז", "בקיצור", "ובכן", "כלומר", "ו", "אחרי", "זה"},
              "en": {"and", "then", "so", "after", "that", "finally", "also", "now", "well", "basically"}}


def _norm(s: str) -> str:
    return re.sub(r"[^\w֐-׿ ]", "", s).strip().lower()


def phrases(words: list, gap: float = 0.5) -> list[list[int]]:
    out, cur = [], []
    for i, w in enumerate(words):
        if cur and (w["s"] - words[cur[-1]]["e"] >= gap):
            out.append(cur); cur = []
        cur.append(i)
    if cur:
        out.append(cur)
    return out


def find(words: list, lang: str = "he", gap: float = 0.5) -> list[dict]:
    ph = phrases(words, gap)
    text = [_norm(" ".join(words[i]["w"] for i in p)) for p in ph]
    conn = CONNECTORS.get(lang, CONNECTORS["en"])
    drop = set()
    for k in range(len(ph) - 1):
        a, b = text[k], text[k + 1]
        if not a:
            continue
        # 1. repeated phrase (or the next phrase restarts with it)
        if SequenceMatcher(None, a, b).ratio() >= 0.8 or (len(a) >= 4 and b.startswith(a)):
            drop.add(k)
    # 2. runs of short connector-only phrases: keep the last one
    k = 0
    while k < len(ph):
        j = k
        while j < len(ph) and len(ph[j]) <= 3 and all(t in conn for t in text[j].split()):
            j += 1
        if j - k >= 2:
            drop.update(range(k, j - 1))
        k = max(j, k + 1)
    res = []
    for k in sorted(drop):
        p = ph[k]
        res.append({"phrase": " ".join(words[i]["w"] for i in p), "words": p,
                    "a": words[p[0]]["s"], "b": words[p[-1]]["e"], "next_s": words[ph[k + 1][0]]["s"] if k + 1 < len(ph) else None})
    return res


def subtract(segments: list, cuts: list, fps: int = 30) -> list:
    """Remove [a, b) intervals from frame-aligned segments."""
    fr = lambda t: round(t * fps) / fps
    out = []
    for s, e in segments:
        pieces = [(s, e)]
        for a, b in cuts:
            a, b = fr(a), fr(b)
            nxt = []
            for x, y in pieces:
                if b <= x or a >= y:
                    nxt.append((x, y)); continue
                if a - x >= 1 / fps:
                    nxt.append((x, a))
                if y - b >= 1 / fps:
                    nxt.append((b, y))
            pieces = nxt
        out.extend(pieces)
    return [(a, b) for a, b in out if b - a >= 2 / fps]
