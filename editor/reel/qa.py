"""Quality gates for a finished reel: what a picky editor checks before sending a cut.

timeline(tl)           - before render: captions inside the reel, no overlaps, reading speed, cut segments in order.
video(mp4, tl)         - after render + master: duration, loudness and true peak, dead air left in, clicks on cut
                         points, black or frozen picture (footage only).
Each issue: dict(rule, severity 'fail'|'warn', detail, where). he(issues) turns them into one Hebrew line."""
import json, re, subprocess
import numpy as np

READ_CPS = {"he": 17.0, "en": 20.0}    # characters per second a viewer can read comfortably

def timeline(tl: dict) -> list[dict]:
    out, dur = [], tl["duration"]
    caps = tl.get("captions") or []
    mode = ((tl.get("tokens") or {}).get("caption") or {}).get("mode", "phrase")
    static = "karaoke" not in mode and "pop" not in mode   # words that light up as spoken are read along with the voice
    for c in caps:
        if c["s"] < -0.01 or c["e"] > dur + 0.05:
            out.append(dict(rule="caption-outside", severity="fail", detail=f"{c['s']:.2f}-{c['e']:.2f} of {dur:.2f}", where=c["s"]))
        chars = sum(len(w["w"]) for w in c["words"])
        cps = chars / max(0.7, c["e"] - c["s"])
        if static and cps > READ_CPS.get(tl.get("lang"), 20.0) * 1.35:
            out.append(dict(rule="caption-too-fast", severity="warn", detail=f"{cps:.0f} chars/s", where=c["s"]))
    for a, b in zip(caps, caps[1:]):
        if b["s"] < a["e"] - 0.02:
            out.append(dict(rule="caption-overlap", severity="fail", detail=f"{a['e']:.2f} > {b['s']:.2f}", where=b["s"]))
    pieces = sorted([(c["at"], c["out"] - c["in"]) for c in tl.get("clips") or []] +
                    [(g["at"], g["out"] - g["in"]) for g in (tl.get("audio") or {}).get("segments") or []])
    if pieces and pieces[0][0] > 0.05:
        out.append(dict(rule="pieces-gap", severity="fail", detail=f"nothing before {pieces[0][0]:.2f}s", where=0.0))
    if pieces and max(a + da for a, da in pieces) < dur - 0.05:
        out.append(dict(rule="pieces-gap", severity="fail", detail=f"nothing after {max(a + da for a, da in pieces):.2f}s", where=dur))
    for (a, da), (b, _) in zip(pieces, pieces[1:]):
        if b < a + da - 0.02:
            out.append(dict(rule="pieces-overlap", severity="fail", detail=f"{a:.2f}+{da:.2f} > {b:.2f}", where=b))
        elif b > a + da + 0.05:
            out.append(dict(rule="pieces-gap", severity="fail", detail=f"hole {b - a - da:.2f}s", where=a + da))
    return out

def _probe_dur(path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                capture_output=True, text=True).stdout or 0)

def _ffmpeg_log(path, vf=None, af=None) -> str:
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path)]
    if vf: cmd += ["-vf", vf]
    else: cmd += ["-vn"]
    if af: cmd += ["-af", af]
    else: cmd += ["-an"]
    return subprocess.run(cmd + ["-f", "null", "-"], capture_output=True, text=True).stderr

def _audio(path, sr=48000) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32)

def cut_times(tl: dict) -> list[float]:
    """Output times where two pieces of different source time meet (jump cuts, tightened pauses)."""
    ps = sorted((c["at"], c["in"], c["out"]) for c in (tl.get("clips") or []) + ((tl.get("audio") or {}).get("segments") or []))
    return [b[0] for a, b in zip(ps, ps[1:]) if abs(b[1] - a[2]) > 0.02]

def clicks(y: np.ndarray, times: list[float], sr=48000) -> list[float]:
    """A click is a sample jump far above the local texture: max |dy| within 6 ms of the cut vs. the 95th percentile
    of |dy| in the 300 ms around it."""
    bad = []
    dy = np.abs(np.diff(y)) if len(y) > 1 else np.zeros(1)
    for t in times:
        k = int(t * sr); w, ctx = int(0.006 * sr), int(0.15 * sr)
        if k - ctx < 0 or k + ctx >= len(dy): continue
        near = dy[k - w:k + w].max(); local = np.percentile(np.r_[dy[k - ctx:k - w], dy[k + w:k + ctx]], 95) + 1e-6
        if near > 0.04 and near / local > 6:
            bad.append(round(t, 2))
    return bad

def video(mp4, tl: dict, pace: dict | None = None, loudness_target=-14.0) -> list[dict]:
    out = []; dur = _probe_dur(mp4)
    if abs(dur - tl["duration"]) > 0.25:
        out.append(dict(rule="duration", severity="fail", detail=f"file {dur:.2f}s vs timeline {tl['duration']:.2f}s"))
    log = _ffmpeg_log(mp4, af="ebur128=peak=true")
    m = re.search(r"Integrated loudness:\s+I:\s+(-?[\d.]+) LUFS", log); tp = re.search(r"True peak:\s+Peak:\s+(-?[\d.]+) dBFS", log)
    if m and abs(float(m.group(1)) - loudness_target) > 1.5:
        out.append(dict(rule="loudness", severity="warn", detail=f"{float(m.group(1)):.1f} LUFS (target {loudness_target})"))
    if tp and float(tp.group(1)) > -0.5:
        out.append(dict(rule="true-peak", severity="warn", detail=f"{float(tp.group(1)):.1f} dBTP"))
    if pace:   # dead air longer than the language allows (plus margin) means tightening missed something
        lim = pace["max_gap"] + 0.35
        log = _ffmpeg_log(mp4, af=f"silencedetect=noise=-42dB:d={lim:.2f}")
        for a, b in re.findall(r"silence_start: ([\d.]+)[\s\S]*?silence_end: ([\d.]+)", log):
            if float(a) > 0.3 and float(b) < dur - 0.3:
                out.append(dict(rule="dead-air", severity="warn", detail=f"{float(b) - float(a):.2f}s", where=round(float(a), 2)))
    times = cut_times(tl)
    if times:
        bad = clicks(_audio(mp4), times)
        if bad:
            out.append(dict(rule="click", severity="warn", detail=f"{len(bad)} of {len(times)} cuts", where=bad[0]))
    if tl.get("clips"):
        log = _ffmpeg_log(mp4, vf="blackdetect=d=0.25:pix_th=0.06")
        for a, d in re.findall(r"black_start:([\d.]+) black_end:[\d.]+ black_duration:([\d.]+)", log):
            out.append(dict(rule="black", severity="fail", detail=f"{float(d):.2f}s", where=float(a)))
        log = _ffmpeg_log(mp4, vf="freezedetect=n=0.002:d=1.5")
        for a in re.findall(r"freeze_start: ([\d.]+)", log):
            out.append(dict(rule="frozen", severity="warn", detail="picture does not move", where=float(a)))
        for a, b in empty_picture(mp4):
            out.append(dict(rule="empty-picture", severity="warn", detail=f"{b - a:.1f}s with almost nothing in frame", where=round(a, 1)))
    return out

def empty_picture(mp4, fps=2, min_s=1.5, tile_std=6.0, share=0.65) -> list[tuple]:
    """Stretches where the frame is nearly flat (a crop of an empty background, a dark corner of a slide): at least
    `share` of an 8x6 tile grid has grey-level std under tile_std. Captions and titles cover only a few tiles."""
    W, H = 108, 192
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-vf", f"fps={fps},scale={W}:{H},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    n = len(raw) // (W * H)
    if not n:
        return []
    fr = np.frombuffer(raw[: n * W * H], np.uint8).reshape(n, H, W).astype(np.float32)
    tiles = fr.reshape(n, 8, H // 8, 6, W // 6).std(axis=(2, 4))           # n x 8 x 6
    flat = (tiles < tile_std).mean(axis=(1, 2)) >= share
    out, k = [], 0
    while k < n:
        if flat[k]:
            j = k
            while j < n and flat[j]: j += 1
            if (j - k) / fps >= min_s: out.append((k / fps, j / fps))
            k = j
        else:
            k += 1
    return out

HE = {"caption-outside": "כתובית מחוץ לריל", "caption-too-fast": "כתובית מהירה מדי לקריאה", "caption-overlap": "כתוביות עולות זו על זו",
      "pieces-overlap": "קטעים חופפים", "pieces-gap": "חור בין קטעים", "duration": "אורך הקובץ לא תואם", "loudness": "עוצמת שמע",
      "true-peak": "שמע חזק מדי", "dead-air": "שתיקה ארוכה שנשארה", "click": "קליק בנקודת חיתוך", "black": "מסך שחור",
      "frozen": "תמונה קפואה", "empty-picture": "תמונה ריקה (החיתוך פספס את הנושא)"}

def he(issues: list[dict]) -> str:
    if not issues:
        return "בדיקת איכות: עבר ✓"
    seen = {}
    for i in issues:
        seen.setdefault(i["rule"], []).append(i)
    parts = []
    for r, xs in seen.items():
        w = xs[0].get("where")
        parts.append(f"{HE.get(r, r)}" + (f" ({len(xs)})" if len(xs) > 1 else "") + (f" ב-{w:.1f} שנ'" if isinstance(w, (int, float)) else ""))
    mark = "✗" if any(i["severity"] == "fail" for i in issues) else "!"
    return f"בדיקת איכות {mark}: " + ", ".join(parts)
