"""Speed ramps with smooth easing (FX_PACK).

A ramp is a list of speed keys over the OUTPUT clip, e.g. [(0, 1.0), (0.35, 0.3), (0.7, 0.3), (1, 2.2)].
Between keys speed follows an ease-in-out curve, so there is never a sudden jump. Output frame n shows
source position p(n) (fractional); slow parts blend the two neighbouring source frames, so slow motion
never stutters. Picture only - fashion/visual mode puts music under it.
"""
from __future__ import annotations

import subprocess
from collections import deque

import numpy as np

from editor.fx.subject import frames, probe


def ease(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def speed_at(keys, u):
    for (u0, s0), (u1, s1) in zip(keys, keys[1:]):
        if u <= u1:
            return s0 + (s1 - s0) * ease((u - u0) / max(1e-6, u1 - u0))
    return keys[-1][1]


def plan(src_frames: int, keys, fps: float = 30.0) -> list[float]:
    """Source positions (frame units) for each output frame, consuming exactly src_frames."""
    grid = np.linspace(0, 1, 2001)
    mean_speed = float(np.mean([speed_at(keys, u) for u in grid]))
    n_out = max(2, int(round(src_frames / mean_speed)))
    sp = np.array([speed_at(keys, (i + 0.5) / n_out) for i in range(n_out)])
    pos = np.concatenate([[0.0], np.cumsum(sp)])[:-1]
    pos *= (src_frames - 1) / max(1e-6, pos[-1] + sp[-1] * 0.5)
    return [float(min(src_frames - 1, p)) for p in pos]


def render(src: str, start: float, dur: float, keys, out: str, size=None, fps: float = 30.0) -> dict:
    W, H, _, _ = probe(src)
    if size:
        W, H = size
    n_src = int(round(dur * fps))
    pos = plan(n_src, keys, fps)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
                            "-i", "-", "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p", "-g", "15", "-bf", "0", out],
                            stdin=subprocess.PIPE)
    it = frames(src, W, H, fps, start, dur + 0.2)
    buf: deque = deque(); base = 0  # buf[0] is source frame `base`
    for p in pos:
        need = int(np.floor(p)) + 1
        while base + len(buf) <= need:
            try:
                buf.append(next(it).astype(np.float32))
            except StopIteration:
                break
        while len(buf) > 2 and base < int(np.floor(p)):
            buf.popleft(); base += 1
        i0 = min(len(buf) - 1, int(np.floor(p)) - base); i1 = min(len(buf) - 1, i0 + 1)
        f = p - np.floor(p)
        img = buf[i0] * (1 - f) + buf[i1] * f if i1 != i0 else buf[i0]
        enc.stdin.write(np.clip(img, 0, 255).astype(np.uint8).tobytes())
    enc.stdin.close(); enc.wait()
    return {"out": out, "frames": len(pos), "duration": round(len(pos) / fps, 3), "source_duration": dur}
