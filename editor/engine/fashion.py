"""Luxury Visual / Fashion: picture-only footage cut to a real MUSIC_MASTER track.

  grid      cuts sit on the track's measured beats: one shot per bar before the drop, one per two beats after it
  drop      the window is chosen so the strongest drop lands ~40 % in; the shot into it is a speed ramp
            (slow-motion hang, then a rush onto the drop), with a flash + chroma split + impact on the drop
  light     real light-leak overlays (Mixkit, screen-blended) on the intro and the drop
  sound     the track itself (never synthesised) + SFX on 30-40 % of the cuts, each peak on its cut frame
  text      none (iron rule 5). `english` adds one minimal English line only when the owner asks for it
"""
from __future__ import annotations

import json
import random
import shutil
import subprocess
import numpy as np
from pathlib import Path

from editor.engine import assets
from editor.engine.mix import peak_align
from editor.fx import speed_ramp, studio

W, H, FPS = 1080, 1920, 30
RAMP = [(0.0, 1.0), (0.4, 0.32), (0.78, 0.32), (1.0, 2.6)]


def _probe(p: str) -> tuple[int, int, float]:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", p], capture_output=True, text=True)
    j = json.loads(r.stdout)
    s = j["streams"][0]
    return int(s["width"]), int(s["height"]), float(j["format"]["duration"])



DARK_YHIGH = 40   # 90th-percentile luma (16-235) below this reads as an almost black frame on a phone


def _yhigh(p: str) -> float:
    """Mean 90th-percentile luma, one sample a second: low means the picture is mostly black (tiny lights only)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-vf", "fps=1,scale=64:-2,signalstats,"
                        "metadata=print:key=lavfi.signalstats.YHIGH:file=-", "-f", "null", "-"], capture_output=True, text=True)
    vals = [float(x.split("=")[1]) for x in r.stdout.split() if x.startswith("lavfi.signalstats.YHIGH=")]
    return float(np.mean(vals)) if vals else 255.0

def _window(track: dict, bars: int) -> tuple[float, float, float | None]:
    bar = 4 * 60.0 / track["bpm"]
    total = bars * bar
    dbs = track["downbeats"]
    drops = sorted(track.get("drops") or [], key=lambda d: -d["jump_db"])
    if drops:
        d = drops[0]["t"]
        want = d - 0.4 * total
        start = max([x for x in dbs if x <= want] or [dbs[0]])
        if start + total > track["duration_s"] - 1:
            start = max(dbs[0], track["duration_s"] - 1 - total)
        if start <= d < start + total:
            return start, total, d - start
    s15 = track.get("best_15s_start") or 0.0
    start = min(dbs, key=lambda x: abs(x - s15))
    return start, total, None


def _mean_speed(keys) -> float:
    import numpy as np
    return float(np.mean([speed_ramp.speed_at(keys, u) for u in np.linspace(0, 1, 2001)]))



def _normalize(src: str, t0: float, d: float, dst: Path):
    """Only the used piece, re-encoded at a constant 30 fps with a keyframe every 15 frames and 6 frames of slack.
    Stock files with variable frame rate or long GOPs make Remotion's extractor fail ("no frame found at position")."""
    import subprocess
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-i", str(src), "-t", f"{d + 6 / FPS:.3f}", "-an",
                    "-vf", f"fps={FPS},scale='min(1080,iw)':-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                    "-pix_fmt", "yuv420p", "-g", "15", "-bf", "0", "-movflags", "+faststart", str(dst)], check=True)


def _to_seq(mp4: Path) -> str:
    """Frames of a shot as WebP images (rendered through <Img>): Remotion 4.0.547's video extractor on Windows fails
    at random positions ("no frame found") even on CFR, GOP-15, B-frame-free files. bgra, never yuva420p (libwebp
    conditional replenishment rewrites unchanged 16x16 blocks across a sequence)."""
    d = mp4.with_name(mp4.stem + "_seq")
    d.mkdir(exist_ok=True)
    for f in d.glob("*.webp"):
        f.unlink()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp4), "-c:v", "libwebp", "-pix_fmt", "bgra", "-quality", "90",
                    "-compression_level", "2", "-start_number", "0", str(d / "%06d.webp")], check=True)
    return f"shots/{d.name}"

def build(sources: list[str], out_dir: str, music_folder: str = "01_Luxury_Fashion_Runway", track_id: str | None = None,
          bars: int = 8, preset_id: str = "paris_night", seed: int = 11, overlays: list[str] | None = None,
          english: str | None = None) -> dict:
    rng = random.Random(seed)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    preset = studio.presets()[preset_id]
    tracks = [t for t in assets.music()["tracks"] if t["folder"] == music_folder and t.get("full_track", True)]
    track = next(t for t in tracks if t["id"] == track_id) if track_id else \
        max(tracks, key=lambda t: (bool(t.get("drops")), t.get("grid_confidence", 0), rng.random()))
    start, total, drop = _window(track, bars)
    total = round(total * FPS) / FPS
    beats = [b - start for b in track["beat_grid"] if start - 1e-3 <= b < start + total - 0.05]
    beat_len = track.get("beat_s") or 60.0 / track["bpm"]
    # ---- cut grid ----
    cuts = [0.0]
    for i, b in enumerate(beats[1:], 1):
        after = drop is not None and b >= drop - 1e-3
        step = 2 if after else 4
        if i % step == 0 and total - b > beat_len * 1.5:
            cuts.append(round(b, 4))
    if drop is not None and not any(abs(c - drop) < 0.05 for c in cuts):
        cuts.append(round(drop, 4)); cuts.sort()
    edges = cuts + [total]
    # ---- shots ----
    lum = {s: _yhigh(s) for s in sources}
    bright = [s for s in sources if lum[s] >= DARK_YHIGH]
    rejected_dark = [Path(s).name for s in sources if s not in bright] if len(bright) >= 4 else []
    if rejected_dark:
        sources = bright
    src_info = {s: _probe(s) for s in sources}
    order = list(sources); rng.shuffle(order)
    (out / "shots").mkdir(exist_ok=True)
    clips, prev, used_in = [], None, {}
    ramp_idx = next((i for i in range(len(edges) - 1) if drop is not None and abs(edges[i + 1] - drop) < 0.05), None)
    for i in range(len(edges) - 1):
        a, b = edges[i], edges[i + 1]
        d = b - a
        cands = [s for s in order if s != prev] or order
        s = min(cands, key=lambda x: (used_in.get(x, 0), rng.random()))
        used_in[s] = used_in.get(s, 0) + 1; prev = s
        sw, sh, sdur = src_info[s]
        if i == ramp_idx:
            need = (d + 2 / FPS) * _mean_speed(RAMP)   # a frame of slack: the clip must never run past the file
            t0 = rng.uniform(0.3, max(0.31, sdur - need - 0.3))
            rp = out / "shots" / f"ramp{i}.mp4"
            speed_ramp.render(s, t0, need, RAMP, str(rp))
            src_rel, cin = f"shots/{rp.name}", 0.0
        else:
            t0 = rng.uniform(0.3, max(0.31, sdur - d - 0.3))
            name = f"shot{i}.mp4"
            _normalize(s, t0, d, out / "shots" / name)
            src_rel, cin = f"shots/{name}", 0.0
        push = i % 2 == 0
        z0, z1 = (1.0, 1.09) if push else (1.1, 1.02)
        dx = rng.choice([-0.012, 0.0, 0.012])
        keys = [{"t": a, "x": 0.5 - dx, "y": 0.5, "z": z0}, {"t": b, "x": 0.5 + dx, "y": 0.5, "z": z1}]
        seq = _to_seq(out / src_rel)
        clips.append({"src": src_rel, "seq": seq, "in": round(cin, 4), "out": round(cin + d, 4), "at": round(a, 4), "sw": sw, "sh": sh,
                      "ax": 0.5, "ay": 0.5, "keys": keys, "css": preset["subject"].get("css_visual") or None, "ramp": i == ramp_idx,
                      "source": Path(s).name})
    # ---- light, transitions ----
    fx, ovs = [], []
    ov_files = list(overlays or [])
    rng.shuffle(ov_files)
    (out / "ov").mkdir(exist_ok=True)

    def overlay(at, d, opacity):
        if not ov_files:
            return
        src = ov_files[len(ovs) % len(ov_files)]
        name = f"ov{len(ovs)}.mp4"
        _normalize(src, rng.uniform(0.5, 3.0), d, out / "ov" / name)
        ovs.append({"src": f"ov/{name}", "at": round(max(0.0, at), 3), "d": round(d, 3), "in": 0.0,
                    "opacity": opacity, "blend": "screen", "source": Path(src).name})
    overlay(0.0, min(1.6, edges[1] + 0.4), 0.75)
    if drop is not None:
        overlay(drop - 0.25, 1.3, 0.9)
        fx += [{"kind": "flash", "t": drop, "d": 0.18, "amount": 0.55}, {"kind": "chroma", "t": drop, "d": 0.4, "amount": 16}]
    # whips on every third remaining cut, never on the drop (it has its own hit)
    inner = [c for c in cuts[1:] if drop is None or abs(c - drop) > 0.05]
    whips = inner[1::3]
    for c in whips:
        fx.append({"kind": "whip", "t": c, "d": 0.26, "dir": rng.choice([-1, 1]), "amount": 9})
    # ---- sound: SFX on 30-40 % of the cuts, peak on the cut ----
    major = len(cuts) - 1
    want = max(1, round(0.35 * major))
    used, sfx = set(), []
    if drop is not None:
        r = assets.pick_sfx(["02_Risers_Buildups"], rng, used, max_ms=4000, shapes=None)
        sfx.append({"path": str(assets.sfx_path(r)), "id": r["id"], "cut": drop, "peak_ms": r["peak_ms"],
                    "at": round(peak_align(drop, r["peak_ms"]), 4), "gain_db": round(-16 - r["peak_dbfs"], 1), "why": "riser into the drop"})
    for c in whips:
        if len(sfx) >= want:
            break
        x = assets.pick_sfx(["01_Whooshes_Transitions"], rng, used, max_ms=1500, shapes={"whoosh_arc", "transient_hit"})
        sfx.append({"path": str(assets.sfx_path(x)), "id": x["id"], "cut": c, "peak_ms": x["peak_ms"],
                    "at": round(peak_align(c, x["peak_ms"]), 4), "gain_db": round(-14 - x["peak_dbfs"], 1), "why": "whip"})
    rest = [c for c in inner if c not in whips]
    while len(sfx) < want and rest:
        c = rest.pop(rng.randrange(len(rest)))
        x = assets.pick_sfx(["03_Impacts_Hits_Drops"], rng, used, max_ms=1500)
        sfx.append({"path": str(assets.sfx_path(x)), "id": x["id"], "cut": c, "peak_ms": x["peak_ms"],
                    "at": round(peak_align(c, x["peak_ms"]), 4), "gain_db": round(-18 - x["peak_dbfs"], 1), "why": "accent hit"})
    music = {"path": str(assets.music_path(track)), "start": round(start, 4), "gain_db": 0.0, "id": track["id"], "title": track["title"],
             "artist": track["artist"], "bpm": track["bpm"], "licence": track["license"]}
    type_items = []
    if english:   # only on explicit request: one small English line, bottom third, no Hebrew
        type_items.append({"s": 0.4, "e": min(total, 3.2), "text": english, "lines": [english], "font": None, "size": 54, "weight": 400,
                           "x": 90, "y": 1420, "w": 900, "h": 70, "align": "left", "anim": "rise", "layer": "front", "color": "#F4EFE6"})
    tl = {"kind": "studio", "version": 1, "width": W, "height": H, "fps": FPS, "duration": total, "lang": "en",
          "fonts": [], "clips": clips, "overlays": ovs, "look": preset["picture"], "type": type_items, "fx": fx,
          "audio": {"src": "mix.m4a"}, "ground": "#000",
          "grid": {"bpm": track["bpm"], "start": start, "beats": [round(b, 4) for b in beats], "cuts": cuts, "drop": drop},
          "sound": {"music": music, "sfx": sfx, "major_transitions": major, "sfx_share": round(len(sfx) / max(1, major), 2)},
          "preset": preset_id, "mode": "fashion", "rejected_dark": rejected_dark}
    return tl
