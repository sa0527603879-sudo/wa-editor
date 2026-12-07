"""Tighten a moment: cut dead air and filler sounds, keep the speaker's rhythm.

An editor does not remove every pause: a short breath between phrases is part of how a person talks, a long
silence or an "umm" is not. The language decides the pace (`edit` in design/languages/*.json):
  max_gap   - a pause longer than this is shortened (seconds)
  keep_gap  - how much silence remains where a pause was cut
  fillers   - drop filler sounds the ASR wrote down ("אממ", "um")
ASR word edges are approximate, so every cut is placed by the audio itself: the speech edge is found on a 10 ms
energy curve and the cut leaves `keep_gap / 2` of real silence on each side. Boundaries sit on the frame grid,
so picture, sound and captions stay in sync.

plan(words, s, e, ...) -> Cut(segments=[(a, b), ...] in source seconds, kept word indexes, saved seconds)
Cut.to_out(t) maps a source time to output time; Cut.words_out(words) gives retimed words for captions."""
import re, subprocess
from dataclasses import dataclass, field
import numpy as np

FILLERS = {
    "he": {"אמ", "אממ", "אמממ", "אה", "אהה", "אההה", "אהם", "אמם", "הממ", "ממ", "מממ", "אום", "אומ", "אהמ", "אע", "אעע"},
    "en": {"um", "umm", "uh", "uhh", "uhm", "erm", "er", "ah", "hmm", "mm", "mmm"},
}
PACE = {   # defaults by language intensity (0 calm .. 3 loud) when a language has no `edit` block
    0: dict(max_gap=0.70, keep_gap=0.34, fillers=True, cut_zoom=1.05),
    1: dict(max_gap=0.45, keep_gap=0.20, fillers=True, cut_zoom=1.08),
    2: dict(max_gap=0.60, keep_gap=0.28, fillers=True, cut_zoom=1.06),
    3: dict(max_gap=0.26, keep_gap=0.10, fillers=True, cut_zoom=1.14),
}   # cut_zoom: framing change on a jump cut inside one shot (1.0 = plain jump cut)
SR = 16000; HOP = 160   # 10 ms energy frames

def pace_for(T: dict) -> dict:
    p = dict(PACE.get(T.get("intensity", 1), PACE[1])); p.update(T.get("edit") or {})
    return p

def _norm(w: str) -> str:
    return re.sub(r"[^\w֐-׿]", "", w).lower()

def is_filler(w: str, lang: str) -> bool:
    return _norm(w) in FILLERS.get(lang, FILLERS["en"])

def energy(path: str, s: float, e: float) -> np.ndarray:
    """dB energy per 10 ms for [s, e] of the source (mono 16 kHz)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, s):.3f}", "-t", f"{e - max(0, s):.3f}", "-i", path, "-vn",
                          "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True).stdout
    y = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    n = len(y) // HOP
    if n == 0:
        return np.full(1, -90.0)
    rms = np.sqrt((y[: n * HOP].reshape(n, HOP) ** 2).mean(1) + 1e-12)
    return 20 * np.log10(rms + 1e-9)

@dataclass
class Cut:
    segments: list = field(default_factory=list)   # [(a, b)] source seconds, frame-aligned, in order
    kept: list = field(default_factory=list)       # indexes into the moment's words that stay
    dropped_fillers: int = 0
    cuts: int = 0
    source_s: float = 0.0
    out_s: float = 0.0

    def to_out(self, t: float) -> float:
        """Source time -> output time (times inside a removed gap snap to the next kept segment's start)."""
        acc = 0.0
        for a, b in self.segments:
            if t < a:
                return acc
            if t <= b:
                return acc + t - a
            acc += b - a
        return acc

    def to_src(self, u: float) -> float:
        acc = 0.0
        for a, b in self.segments:
            if u <= acc + (b - a):
                return a + u - acc
            acc += b - a
        return self.segments[-1][1] if self.segments else 0.0

    def words_out(self, words: list) -> list:
        """Kept words with times in output seconds; a word never crosses into the next segment."""
        out = []
        for i in self.kept:
            w = words[i]; s = self.to_out(w["s"]); e = max(s + 0.05, self.to_out(w["e"]))
            out.append(dict(w, s=round(s, 3), e=round(e, 3), src_i=i))
        return out

    def report(self) -> dict:
        return dict(source_s=round(self.source_s, 2), out_s=round(self.out_s, 2), saved_s=round(self.source_s - self.out_s, 2),
                    cuts=self.cuts, fillers=self.dropped_fillers, segments=len(self.segments))

def plan(words: list, s: float, e: float, lang: str, pace: dict, src_path: str | None = None, fps: int = 30) -> Cut:
    """words: the moment's ASR words (source seconds). s, e: the moment's edges."""
    fr = lambda t: round(t * fps) / fps
    if not words:
        return Cut(segments=[(fr(s), fr(e))], source_s=e - s, out_s=fr(e) - fr(s))
    keep = [i for i, w in enumerate(words) if not (pace.get("fillers", True) and is_filler(w["w"], lang))]
    if not keep:   # nothing but fillers: keep the moment as it is
        keep = list(range(len(words)))
    dropped = len(words) - len(keep)
    pad, max_gap = pace["keep_gap"] / 2, pace["max_gap"]
    lo, hi = s - 0.12, e + 0.25                       # a little air before the first word and after the last
    removed = []                                      # source intervals to cut out
    silences = _silences(src_path, s - 0.3, e + 0.3) if src_path else None
    if silences is None:   # no audio to listen to: trust the ASR gaps
        silences = [(words[i]["e"], words[i + 1]["s"]) for i in range(len(words) - 1)]
    for a, b in silences:
        a, b = max(a, lo), min(b, hi)
        if b - a > max_gap:
            removed.append((a + pad, b - pad))
    if dropped:
        # a filler (and the silence around it) goes; the gap it leaves is closed like any other pause
        kept = set(keep)
        for i, w in enumerate(words):
            if i in kept: continue
            a = words[i - 1]["e"] if i and i - 1 in kept else w["s"]
            b = words[i + 1]["s"] if i + 1 < len(words) and i + 1 in kept else w["e"]
            removed.append((a + pad, b - pad))
    removed.sort(); segs, cur = [], lo
    for a, b in removed:
        if b <= cur or a >= hi: continue
        if a - cur >= 1 / fps: segs.append((cur, a))
        cur = max(cur, b)
    if hi - cur >= 1 / fps: segs.append((cur, hi))
    out = []
    for a, b in segs:   # frame grid; a cut that would remove less than 80 ms is not worth a cut
        a, b = fr(max(0.0, a)), fr(b)
        if out and a - out[-1][1] < 0.08:
            out[-1] = (out[-1][0], b)
        elif b - a >= 1 / fps:
            out.append((a, b))
    total = sum(b - a for a, b in out)
    return Cut(segments=out, kept=keep, dropped_fillers=dropped, cuts=len(out) - 1, source_s=out[-1][1] - out[0][0], out_s=total)

def _silences(src_path: str, a: float, b: float) -> list | None:
    """Silent stretches in [a, b] from the audio: below max(floor + 12 dB, loud speech - 35 dB). Breaths and
    untranscribed "umm" sit in these gaps too, because ASR leaves them out. Speech blips under 60 ms (clicks)
    do not split a silence."""
    db = energy(src_path, a, b)
    if len(db) < 30:
        return None
    thr = max(float(np.percentile(db, 8)) + 12, float(np.percentile(db, 90)) - 35)
    sp = db > thr; k, n, runs = 0, len(sp), []
    while k < n:
        j = k
        while j < n and sp[j] == sp[k]: j += 1
        runs.append([bool(sp[k]), k, j]); k = j
    for r in runs:
        if r[0] and r[2] - r[1] < 6: r[0] = False
    out = []
    for on, k, j in runs:
        if on: continue
        t0, t1 = a + k * HOP / SR, a + j * HOP / SR
        if out and t0 - out[-1][1] < 0.001: out[-1] = (out[-1][0], t1)
        else: out.append((t0, t1))
    return out

def whole(words: list, s: float, e: float, fps: int = 30) -> Cut:
    """No tightening: the moment as one segment (same clock as before stage 2)."""
    a, b = round(s * fps) / fps, round(e * fps) / fps
    return Cut(segments=[(a, b)], kept=list(range(len(words))), source_s=e - s, out_s=b - a)

def remap_envelope(env: list, cut: Cut, s: float, fps_env: int = 10) -> list:
    """An energy envelope sampled over the source moment -> the same envelope on the tightened output clock."""
    if not env:
        return []
    n = int(cut.out_s * fps_env) + 1
    return [env[min(len(env) - 1, max(0, int((cut.to_src(k / fps_env) - s) * fps_env)))] for k in range(n)]
