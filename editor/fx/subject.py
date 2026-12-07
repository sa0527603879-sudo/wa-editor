"""Subject separation for talking-head footage: a clean alpha layer with rim light, a person-free
studio plate, and per-frame face/person boxes for layout + QA.

Pipeline per frame (source resolution, e.g. 720x1280):
  MediaPipe selfie-multiclass -> person probability (1 - background) and face-skin probability
  -> temporal EMA (no flicker) -> guided filter on the RGB frame (hair-aware edges)
  -> anti-halo: edge pixels get their colour re-estimated from the subject interior
     (premultiplied blur), so bright walls never bleed into the edge (no white halo)
  -> rim light on the inner edge, lit from one side (warm by default)
  -> RGBA frame into a VP9-alpha WebM that Remotion composites over the plate.

Never touches the audio.
"""
from __future__ import annotations

import json
import subprocess
import urllib.request
from pathlib import Path

import cv2
import numpy as np

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/"
             "float32/latest/selfie_multiclass_256x256.tflite")
CACHE = Path(__file__).resolve().parents[2] / "data" / "models"
BG, HAIR, BODY, FACE, CLOTHES, OTHER = range(6)


def _model() -> str:
    p = CACHE / Path(MODEL_URL).name
    if not p.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(MODEL_URL, p)
    return str(p)


def probe(path: str) -> tuple[int, int, float, float]:
    r = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate:stream_side_data=rotation:format=duration",
                                   "-of", "json", path], capture_output=True, text=True, check=True).stdout)
    s = r["streams"][0]; w, h = s["width"], s["height"]
    rot = 0
    for sd in s.get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) in (90, 270):
        w, h = h, w
    n, d = s["r_frame_rate"].split("/")
    return w, h, float(n) / float(d), float(r["format"]["duration"])


def frames(path: str, w: int, h: int, fps: float, start: float = 0.0, dur: float | None = None):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", path]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = w * h * 3
    while True:
        b = p.stdout.read(size)
        if len(b) < size:
            break
        yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    p.wait()


def refine(rgb: np.ndarray, prob: np.ndarray) -> np.ndarray:
    """Guided filter -> crisp, hair-aware alpha; then a gentle contrast curve on the soft edge."""
    guide = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    if prob.shape != guide.shape:
        prob = cv2.resize(prob, (guide.shape[1], guide.shape[0]), interpolation=cv2.INTER_LINEAR)
    r = max(4, int(min(rgb.shape[:2]) / 90))
    a = cv2.ximgproc.guidedFilter(guide, prob.astype(np.float32), r, 2e-4)
    a = np.clip((a - 0.25) / 0.55, 0, 1)
    return a * a * (3 - 2 * a)  # smoothstep


def decontaminate(rgb: np.ndarray, a: np.ndarray, k: int = 21) -> np.ndarray:
    """Foreground colour estimate: blur(I*a^2)/blur(a^2) fills edge pixels with interior colour (kills halos)."""
    h, wd = a.shape
    sa = cv2.resize(a, (wd // 2, h // 2), interpolation=cv2.INTER_AREA)
    srgb = cv2.resize(rgb, (wd // 2, h // 2), interpolation=cv2.INTER_AREA).astype(np.float32)
    w = (sa ** 4)[..., None]
    est_s = None
    for kk in (max(3, k // 2 | 1), 41):   # the wide pass reaches across motion-blurred hands
        num = cv2.blur(srgb * w, (kk, kk))
        den = cv2.blur(w, (kk, kk))[..., None]
        e = num / (den + 1e-4)
        est_s = e if est_s is None else np.where(den > 0.02, est_s, e)
    est = cv2.resize(est_s, (wd, h), interpolation=cv2.INTER_LINEAR)
    edge = ((a > 0.02) & (a < 0.97))[..., None]
    # an edge pixel takes the interior colour; it may be darker than it (shadow) but never brighter (halo)
    lum_e = est.mean(-1, keepdims=True); lum_i = rgb.astype(np.float32).mean(-1, keepdims=True)
    mixed = np.where(lum_i > lum_e, est, 0.5 * est + 0.5 * rgb.astype(np.float32))
    return np.where(edge, mixed, rgb.astype(np.float32))


def suppress_bright_fringe(rgb: np.ndarray, fg: np.ndarray, a: np.ndarray, near: int = 31) -> np.ndarray:
    """Bright wall caught between fingers / beside the head reads as a glow (often with alpha ~1). In the edge zone
    (within `near` px of the boundary) compare each pixel with the colour of the subject *deep inside* nearby;
    a pixel much brighter than that is background and fades out. Computed at half size."""
    h, w = a.shape
    sa = cv2.resize(a, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    small = cv2.resize(rgb, (w // 2, h // 2), interpolation=cv2.INTER_AREA).astype(np.float32)
    lum = small.mean(-1)
    sat = small.max(-1) - small.min(-1)
    neutral = np.clip((20 - sat) / 8, 0, 1)   # walls are grey/white; skin is never this unsaturated
    solid = (sa > 0.97).astype(np.uint8)
    inner = cv2.erode(solid, np.ones((near // 2 | 1, near // 2 | 1), np.uint8)).astype(np.float32)
    est = cv2.blur(lum * inner, (41, 41)) / (cv2.blur(inner, (41, 41)) + 1e-4)
    has = cv2.blur(inner, (41, 41)) > 0.03
    excess = lum - est
    k = np.where(has & (inner == 0) & (sa > 0.01), 1 - neutral * (1 - np.clip(1 - (excess - 25) / 45, 0, 1)), 1.0).astype(np.float32)
    k = cv2.GaussianBlur(k, (0, 0), 1.5)
    return a * cv2.resize(k, (w, h), interpolation=cv2.INTER_LINEAR)


def rim(a: np.ndarray, side: str = "left", width: float = 7.0) -> np.ndarray:
    """Inner-edge light band (0..1) lit from one side (computed at half size)."""
    full = a.shape
    a = cv2.resize(a, (full[1] // 2, full[0] // 2), interpolation=cv2.INTER_AREA); width = width / 2
    inside = (a > 0.5).astype(np.uint8)
    d = cv2.distanceTransform(inside, cv2.DIST_L2, 5)
    # inside the solid subject only: soft fringes (motion blur, hair) have d=0 and would otherwise glow at full strength
    solid = np.clip((a - 0.55) / 0.35, 0, 1)
    band = np.exp(-d / width) * solid
    gx = cv2.Sobel(cv2.GaussianBlur(a, (0, 0), 3), cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(cv2.GaussianBlur(a, (0, 0), 3), cv2.CV_32F, 0, 1, ksize=3)
    n = np.sqrt(gx * gx + gy * gy) + 1e-6
    # outward normal = -gradient of alpha; light comes from (lx, ly)
    lx, ly = {"left": (-0.85, -0.5), "right": (0.85, -0.5), "top": (0.0, -1.0)}[side]
    facing = np.clip((-gx / n) * lx + (-gy / n) * ly, 0, 1)
    facing = cv2.GaussianBlur(facing, (0, 0), 6)
    return cv2.resize(np.clip(band * (0.25 + 0.75 * facing), 0, 1), (full[1], full[0]), interpolation=cv2.INTER_LINEAR)


SEG_URL = "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite"
FACE_URL = ("https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/latest/"
            "blaze_face_short_range.tflite")


def _get(url: str) -> bytes:
    p = CACHE / Path(url).name
    if not p.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, p)
    return p.read_bytes()  # buffer, not path: MediaPipe cannot open non-ASCII paths on Windows


def _post(rgb, prob, rim_side, rc, rim_gain):
    a = refine(rgb, prob)
    a = np.clip((a - 0.22) / 0.7, 0, 1)
    a = a * a * (3 - 2 * a)
    fg = decontaminate(rgb, a)
    a = suppress_bright_fringe(rgb, fg, a)
    r = rim(a, rim_side)
    fg = 255 - (255 - fg) * (1 - (r * rim_gain)[..., None] * (rc / 255.0))  # screen blend
    rgba = np.dstack([np.clip(fg, 0, 255).astype(np.uint8), (a * 255).astype(np.uint8)])
    ys, xs = np.where(a[::4, ::4] > 0.5)
    H, W = a.shape
    pb = None if len(xs) < 20 else [round(xs.min() * 4 / W, 4), round(ys.min() * 4 / H, 4),
                                    round((xs.max() - xs.min()) * 4 / W, 4), round((ys.max() - ys.min()) * 4 / H, 4)]
    return rgba, pb, a


def separate(src: str, out_dir: str, start: float = 0.0, dur: float | None = None,
             rim_side: str = "left", rim_rgb=(255, 186, 120), rim_gain: float = 0.55,
             max_frames: int | None = None, workers: int = 8) -> dict:
    """Write subject.webm (RGBA, 30 fps), boxes.json (person + head box per frame) and plate samples."""
    import mediapipe as mp
    from concurrent.futures import ThreadPoolExecutor
    from mediapipe.tasks.python import vision, BaseOptions

    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    W, H, _, total = probe(src)
    fps = 30.0
    seg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
        base_options=BaseOptions(model_asset_buffer=_get(SEG_URL)), running_mode=vision.RunningMode.VIDEO,
        output_confidence_masks=True, output_category_mask=False))
    fdet = vision.FaceDetector.create_from_options(vision.FaceDetectorOptions(
        base_options=BaseOptions(model_asset_buffer=_get(FACE_URL)), min_detection_confidence=0.5))
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", "30",
                            "-i", "-", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", "-g", "15", "-b:v", "0", "-crf", "30",
                            "-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1",
                            str(out / "subject.webm")], stdin=subprocess.PIPE)
    rc = np.array(rim_rgb, np.float32)
    ema = None; boxes = []; acc_bg = []; acc_mask = []; head = None
    sw, sh = W * 384 // H // 2 * 2, 384
    pool = ThreadPoolExecutor(workers); pending = []

    def drain(keep):
        while len(pending) > keep:
            i, rgb, fut, hb = pending.pop(0)
            rgba, pb, a = fut.result()
            enc.stdin.write(rgba.tobytes())
            boxes.append({"t": round(i / fps, 3), "person": pb, "head": hb})
            if i % 45 == 0:
                acc_bg.append(rgb.copy()); acc_mask.append(a > 0.05)

    for i, rgb in enumerate(frames(src, W, H, fps, start, dur)):
        if max_frames and i >= max_frames:
            break
        small = cv2.resize(rgb, (sw, sh), interpolation=cv2.INTER_AREA)
        res = seg.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(small)), int(i * 1000 / fps))
        prob = res.confidence_masks[0].numpy_view().reshape(sh, sw).copy()
        ema = prob if ema is None else 0.55 * prob + 0.45 * ema
        if i % 3 == 0:
            d = fdet.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(small))).detections
            if d:
                bb = max(d, key=lambda x: x.bounding_box.width).bounding_box
                x, y, w, h = bb.origin_x / sw, bb.origin_y / sh, bb.width / sw, bb.height / sh
                # head box = face box grown for hair, ears, peyot and beard
                head = [round(x - 0.2 * w, 4), round(y - 0.38 * h, 4), round(1.4 * w, 4), round(1.6 * h, 4)]
        pending.append((i, rgb, pool.submit(_post, rgb, ema.copy(), rim_side, rc, rim_gain), head))
        drain(workers * 2)
    drain(0)
    pool.shutdown()
    enc.stdin.close(); enc.wait()
    (out / "boxes.json").write_text(json.dumps({"fps": fps, "w": W, "h": H, "start": start, "boxes": boxes}), encoding="utf-8")
    np.save(out / "plate_frames.npy", np.stack(acc_bg)); np.save(out / "plate_masks.npy", np.stack(acc_mask))
    return {"subject": str(out / "subject.webm"), "boxes": str(out / "boxes.json"), "w": W, "h": H, "frames": len(boxes)}


def pushpull(img: np.ndarray, valid: np.ndarray) -> np.ndarray:
    levels = [(img * valid[..., None], valid)]
    while min(levels[-1][1].shape) > 4:
        pi, pv = levels[-1]
        levels.append((cv2.resize(pi, (pi.shape[1] // 2, pi.shape[0] // 2), interpolation=cv2.INTER_AREA),
                       cv2.resize(pv, (pv.shape[1] // 2, pv.shape[0] // 2), interpolation=cv2.INTER_AREA)))
    pi, pv = levels[-1]
    cur = pi / np.maximum(pv, 1e-6)[..., None]
    for pi, pv in reversed(levels[:-1]):
        up = cv2.resize(cur, (pi.shape[1], pi.shape[0]), interpolation=cv2.INTER_LINEAR)
        w = np.clip(pv * 4, 0, 1)[..., None]
        cur = w * (pi / np.maximum(pv, 1e-6)[..., None]) + (1 - w) * up
    return cur


def clean_plate(out_dir: str) -> np.ndarray:
    """Person-free background (RGB, source size): per-pixel median of frames where the pixel is not
    covered, holes (always covered) inpainted."""
    out = Path(out_dir)
    fr = np.load(out / "plate_frames.npy").astype(np.float32); mk = np.load(out / "plate_masks.npy")
    # the person sits still, so a per-frame median leaks body pixels wherever a mask missed an edge.
    # Treat the union of every mask (grown 40 px) as the hole and fill all of it smoothly.
    union = cv2.dilate(mk.any(axis=0).astype(np.uint8), np.ones((81, 81), np.uint8)) > 0
    med = np.median(fr, axis=0)
    hole = union
    # smooth fill of the hole: push-pull pyramid (coarse levels reach every pixel, no fake structure)
    valid = (~hole).astype(np.float32)
    img = med.astype(np.float32)
    fill = pushpull(img, valid)
    med = np.where(hole[..., None], fill, img)
    med = cv2.GaussianBlur(med, (0, 0), 1.0)
    med = np.clip(med, 0, 255).astype(np.uint8)
    return med


def small_masks(subject_webm: str, out_npy: str, w: int = 90, h: int = 160) -> np.ndarray:
    """Alpha of every frame at low resolution (layout + QA collision checks)."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-i", subject_webm, "-vf", f"alphaextract,scale={w}:{h}:flags=area",
                        "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    m = np.frombuffer(p, np.uint8).reshape(-1, h, w)
    np.save(out_npy, m)
    return m
