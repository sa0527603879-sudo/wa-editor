"""Final audio: original voice (cut on the frame grid, 1-frame ramps, NO noise reduction), a real music
track ducked under the voice, SFX placed by peak, then a two-pass loudnorm to -14 LUFS / -1.5 dBTP.

Iron rules enforced here:
  - never synthesise music: `music` must be a file from MUSIC_MASTER (checked)
  - never denoise speech (no afftdn / anlmdn / arnndn anywhere in the chain; checked by tests)
  - SFX peak lands on the cut frame: at = cut - peak_ms (the caller passes the cut time and peak)
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

TARGET_I, TARGET_TP = -14.0, -1.5
FORBIDDEN = ("afftdn", "anlmdn", "arnndn", "afwtdn", "sine=", "aevalsrc", "anoisesrc")


def peak_align(cut_s: float, peak_ms: float) -> float:
    """Iron rule 6: an SFX starts so its loudest moment lands exactly on the cut (place_at = cut - peak)."""
    return max(0.0, cut_s - peak_ms / 1000.0)


def loudness(path: str) -> dict:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace").stderr
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r); tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r)
    return {"I": float(i[-1]) if i else None, "TP": float(tp[-1]) if tp else None}


def _check_chain(fc: str):
    low = fc.lower()
    bad = [f for f in FORBIDDEN if f in low]
    if bad:
        raise ValueError(f"forbidden audio filter in chain: {bad}")


def mix(src: str | None, segments: list, out: str, total: float, music: dict | None = None, sfx: list | None = None,
        voice_gain_db: float = 0.0, fade_frames: int = 1, fps: int = 30) -> dict:
    """segments: [(a, b)] source seconds in output order (voice). music: {path, start, gain_db}.
    sfx: [{path, at, gain_db}] with `at` = output seconds where the sound file starts (already peak-aligned)."""
    if music:
        mp = Path(music["path"]).resolve()
        if "MUSIC_MASTER" not in mp.parts:
            raise ValueError("music must come from MUSIC_MASTER (real licensed tracks only)")
    if src is None:   # visual mode: no voice, the music is the bed and is not ducked
        return _music_only(out, total, music, sfx or [])
    inputs = ["-i", src]
    fc, labels = [], []
    fd = fade_frames / fps
    for k, (a, b) in enumerate(segments):
        d = b - a
        fc.append(f"[0:a]atrim={a:.4f}:{b:.4f},asetpts=PTS-STARTPTS,afade=t=in:d={fd:.3f},afade=t=out:st={max(0, d - fd):.4f}:d={fd:.3f}[v{k}]")
        labels.append(f"[v{k}]")
    fc.append(f"{''.join(labels)}concat=n={len(labels)}:v=0:a=1,highpass=f=60,volume={voice_gain_db:.2f}dB,aresample=48000,asplit=2[voice][key]")
    mixin = ["[voice]"]
    n = 1
    if music:
        inputs += ["-ss", f"{music['start']:.3f}", "-t", f"{total + 0.5:.3f}", "-i", str(music["path"])]
        fo = max(0.0, total - 1.6)
        fc.append(f"[{n}:a]aresample=48000,volume={music['gain_db']:.2f}dB,afade=t=in:d=0.6,afade=t=out:st={fo:.3f}:d=1.6[mus]")
        fc.append("[mus][key]sidechaincompress=threshold=0.03:ratio=5:attack=20:release=450:makeup=1[duck]")
        mixin.append("[duck]"); n += 1
    else:
        fc.append("[key]anullsink")
    for k, x in enumerate(sfx or []):
        inputs += ["-i", str(x["path"])]
        ms = max(0, int(round(x["at"] * 1000)))
        fc.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={x['gain_db']:.2f}dB,adelay={ms}|{ms}[s{k}]")
        mixin.append(f"[s{k}]"); n += 1
    fc.append(f"{''.join(mixin)}amix=inputs={len(mixin)}:normalize=0:duration=first,atrim=0:{total:.4f}[pre]")
    return _finish(inputs, fc, out)


def _music_only(out: str, total: float, music: dict, sfx: list) -> dict:
    if not music:
        raise ValueError("visual mode needs a MUSIC_MASTER track")
    inputs = ["-ss", f"{music['start']:.3f}", "-t", f"{total + 0.5:.3f}", "-i", str(music["path"])]
    fo = max(0.0, total - 1.2)
    fc = [f"[0:a]aresample=48000,aformat=channel_layouts=stereo,volume={music.get('gain_db', 0):.2f}dB,afade=t=in:d=0.05,afade=t=out:st={fo:.3f}:d=1.2[mus]"]
    mixin = ["[mus]"]
    for k, x in enumerate(sfx):
        inputs += ["-i", str(x["path"])]
        ms = max(0, int(round(x["at"] * 1000)))
        fc.append(f"[{k + 1}:a]aresample=48000,aformat=channel_layouts=stereo,volume={x['gain_db']:.2f}dB,adelay={ms}|{ms}[s{k}]")
        mixin.append(f"[s{k}]")
    fc.append(f"{''.join(mixin)}amix=inputs={len(mixin)}:normalize=0:duration=first,atrim=0:{total:.4f}[pre]")
    return _finish(inputs, fc, out)


def _finish(inputs: list, fc: list, out: str) -> dict:
    graph = ";".join(fc)
    _check_chain(graph)
    pre = str(Path(out).with_suffix(".pre.wav"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[pre]", "-ac", "2", "-ar", "48000", pre], check=True)
    # two-pass loudnorm (linear when possible) to -14 LUFS / -1.5 dBTP
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", pre, "-af",
                        f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace").stderr
    j = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
    af = (f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
          f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,"
          f"alimiter=limit={10 ** ((TARGET_TP - 0.3) / 20):.4f}:level=false:attack=3:release=60")
    _check_chain(af)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", pre, "-af", af, "-ar", "48000", "-c:a", "aac", "-b:a", "256k", out], check=True)
    Path(pre).unlink(missing_ok=True)
    return {"out": out, **loudness(out)}
