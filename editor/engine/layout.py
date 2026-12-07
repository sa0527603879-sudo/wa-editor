"""Where the subject is, where the type may go, and how big it can be.

The subject's real alpha (low-res, every frame) is projected into the output frame with the clip's
keys. Type is placed only in the largest free rectangle of the composition's zone, grown by a safety
margin, so it can never sit behind the face or body. QA re-checks the same geometry frame by frame.
"""
from __future__ import annotations

import numpy as np
from PIL import ImageFont

CELL = 10  # px per occupancy cell


def project(mask: np.ndarray, W: int, H: int, sw: int, sh: int, ax: float, ay: float, x: float, y: float, z: float,
            thr: int = 96) -> np.ndarray:
    """Occupancy grid (H/CELL x W/CELL, bool) of a subject alpha mask placed with keys (x, y, z)."""
    gh, gw = H // CELL, W // CELL
    base = H / sh
    vw, vh = sw * base * z, sh * base * z
    left, top = x * W - ax * vw, y * H - ay * vh
    X = (np.arange(gw) + 0.5) * CELL; Y = (np.arange(gh) + 0.5) * CELL
    u = (X - left) / vw; v = (Y - top) / vh
    mh, mw = mask.shape
    ui = np.clip((u * mw).astype(int), 0, mw - 1); vi = np.clip((v * mh).astype(int), 0, mh - 1)
    inside = ((u >= 0) & (u < 1))[None, :] & ((v >= 0) & (v < 1))[:, None]
    occ = mask[vi[:, None], ui[None, :]] >= thr
    return occ & inside


def grow(occ: np.ndarray, px: int) -> np.ndarray:
    import cv2
    k = max(1, int(round(px / CELL))) * 2 + 1
    return cv2.dilate(occ.astype(np.uint8), np.ones((k, k), np.uint8)) > 0


def largest_free(occ: np.ndarray, zone: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    """Largest rectangle of free cells inside zone (x0, y0, x1, y1 in px). Returns px rect (x, y, w, h)."""
    x0, y0, x1, y1 = [int(v // CELL) for v in zone]
    sub = ~occ[y0:y1, x0:x1]
    if sub.size == 0:
        return None
    h = np.zeros(sub.shape[1], int); best = (0, None)
    for r in range(sub.shape[0]):
        h = np.where(sub[r], h + 1, 0)
        st = []  # histogram max rectangle
        for c in range(len(h) + 1):
            cur = h[c] if c < len(h) else 0
            start = c
            while st and st[-1][1] >= cur:
                s0, hh = st.pop()
                area = hh * (c - s0)
                if area > best[0]:
                    best = (area, (s0, r - hh + 1, c - s0, hh))
                start = s0
            st.append((start, cur))
    if not best[1]:
        return None
    c, r, w, hh = best[1]
    return ((x0 + c) * CELL, (y0 + r) * CELL, w * CELL, hh * CELL)


def fit(words: list[str], font_path: str, box_w: int, box_h: int, max_size: int, min_size: int = 46,
        max_lines: int = 4, line_height: float = 1.08) -> dict | None:
    """Biggest size whose greedy line breaks fit the box. Measures with the real font file."""
    for size in range(max_size, min_size - 1, -4):
        f = ImageFont.truetype(font_path, size)
        sp = f.getlength(" ")
        lines, cur, cw = [], [], 0.0
        for w in words:
            wl = f.getlength(w) * 1.06  # safety for shaping/kerning differences vs Chrome
            add = wl if not cur else cw + sp + wl
            if cur and add > box_w:
                lines.append(cur); cur, cw = [w], wl
            else:
                cur.append(w); cw = add
            if wl > box_w:
                break
        else:
            if cur:
                lines.append(cur)
            hh = len(lines) * size * line_height
            if len(lines) <= max_lines and hh <= box_h:
                widths = [f.getlength(" ".join(l)) * 1.06 for l in lines]
                return {"size": size, "lines": [" ".join(l) for l in lines], "w": int(max(widths)), "h": int(hh),
                        "line_height": line_height}
    return None
