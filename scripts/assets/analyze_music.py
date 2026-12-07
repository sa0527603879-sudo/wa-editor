"""Analyse every track in MUSIC_MASTER: BPM, beat grid, downbeats, drops, loudness.

Writes <music_dir>/music_catalog.json, used by editor/sound/music.py.
usage: python scripts/assets/analyze_music.py <music_dir>
"""
import json, re, subprocess, sys
from pathlib import Path

import numpy as np
import librosa

SR = 22050


def lufs(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true",
                        "-f", "null", "-"], capture_output=True, text=True, errors="replace")
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    p = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    return (float(i[-1]) if i else None), (float(p[-1]) if p else None)


def mmss(s):
    m = re.match(r"(\d+):(\d+)", s or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def analyse(path):
    y, sr = librosa.load(str(path), sr=SR, mono=True)
    dur = len(y) / sr
    HOP = 256  # ~11.6 ms; librosa's default 512 quantises tempo to a few fixed values (e.g. 123.0)
    onset = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    tempo, beats = librosa.beat.beat_track(onset_envelope=onset, sr=sr, hop_length=HOP, units="frames", tightness=120)
    tempo = float(np.atleast_1d(tempo)[0])
    bt = librosa.frames_to_time(beats, sr=sr, hop_length=HOP)
    # tempo = median inter-beat interval (robust to the odd missed/extra beat);
    # confidence = how much stronger the onsets on the beats are than the track's average onset
    if len(bt) >= 16:
        tempo = 60.0 / float(np.median(np.diff(bt)))
        fi = np.clip(librosa.time_to_frames(bt, sr=sr, hop_length=HOP), 0, len(onset) - 1)
        ratio = float(onset[fi].mean() / (onset.mean() + 1e-9))
        grid_conf = float(np.clip((ratio - 1.0) / 3.0, 0, 1))
    else:
        grid_conf = 0.0
    # fold half/double tempo into a musical 70-170 range
    while tempo < 70 and len(bt):
        tempo *= 2
    while tempo > 170:
        tempo /= 2; bt = bt[::2]
    # downbeat phase: the beat offset (0-3) whose beats carry the most low-end onset energy
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=512))
    low = S[: int(200 / (sr / 2048))].sum(0)
    bf = librosa.time_to_frames(bt, sr=sr)
    bf = bf[bf < len(low)]
    phase = int(np.argmax([low[bf[k::4]].mean() if len(bf[k::4]) else 0 for k in range(4)])) if len(bf) >= 8 else 0
    downbeats = bt[phase::4]
    # energy curve (1 s RMS, dB) and drops: a downbeat where the next 4 s are >= 5 dB louder than the 4 s before
    hop = 512
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    t_rms = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
    db = 20 * np.log10(rms + 1e-6)
    def win(a, b):
        m = (t_rms >= a) & (t_rms < b)
        return float(np.mean(db[m])) if m.any() else -80.0
    drops = []
    for d in downbeats:
        if d < 3 or d > dur - 4:
            continue
        jump = win(d, d + 4) - win(d - 4, d)
        if jump >= 6:
            drops.append({"t": round(float(d), 3), "jump_db": round(jump, 1)})
    # keep the strongest per 8 s
    drops.sort(key=lambda x: -x["jump_db"])
    kept = []
    for x in drops:
        if all(abs(x["t"] - k["t"]) > 8 for k in kept):
            kept.append(x)
    kept.sort(key=lambda x: x["t"])
    # loudest 15 s window = best section for a short reel
    step = int(1 / (hop / sr))
    best, best_t = -99, 0.0
    for i in range(0, max(1, len(db) - 15 * step), step):
        v = float(np.mean(db[i:i + 15 * step]))
        if v > best:
            best, best_t = v, float(t_rms[i])
    best_t = float(downbeats[np.argmin(np.abs(downbeats - best_t))]) if len(downbeats) else best_t
    energy = [round(win(a, a + 1), 1) for a in range(int(dur))]
    cent = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)))
    I, P = lufs(path)
    return {
        "duration_s": round(dur, 2), "bpm": round(tempo, 1), "beat_s": round(60 / tempo, 4) if tempo else None,
        "beat_grid": [round(float(b), 3) for b in bt],
        "downbeats": [round(float(b), 3) for b in downbeats],
        "first_beat_s": round(float(bt[0]), 3) if len(bt) else 0.0,
        "drops": kept[:6], "grid_confidence": round(grid_conf, 2), "best_15s_start": round(best_t, 3),
        "energy_db_per_s": energy, "centroid_hz": round(cent),
        "integrated_lufs": I, "true_peak_dbfs": P,
    }


def main():
    root = Path(sys.argv[1])
    src = {s["file"]: s for s in json.loads((root / "sources.json").read_text(encoding="utf-8"))}
    cat = {"generated": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
           "analyser": "librosa " + librosa.__version__, "tracks": []}
    for f in sorted(root.glob("0*/*.mp3")):
        rel = f"{f.parent.name}/{f.name}"
        a = analyse(f)
        s = src.get(rel, {})
        listed = mmss(s.get("listed_duration"))
        a["full_track"] = bool(listed is None or abs(listed - a["duration_s"]) <= 3)
        cat["tracks"].append({"id": f.stem, "file": rel, "folder": f.parent.name,
                              **{k: s.get(k) for k in ("title", "artist", "mixkit_id", "tags", "source", "license", "license_url", "url")},
                              **a})
        print(f"{rel[:60]:60s} bpm {a['bpm']:6.1f} dur {a['duration_s']:6.1f} drops {len(a['drops'])} "
              f"lufs {a['integrated_lufs']} full {a['full_track']}", flush=True)
    (root / "music_catalog.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
