"""Faces (MediaPipe BlazeFace) and people (MediaPipe EfficientDet-Lite 'person') sampled at a fixed rate.
Boxes are normalised [0..1] (x, y, w, h). People boxes rescue wide/stage shots where faces are tiny."""
import urllib.request
from pathlib import Path
import cv2
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions

CACHE = Path.home() / ".cache" / "wa-editor" / "models"
URLS = {"face": "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/latest/blaze_face_short_range.tflite",
        "obj": "https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/latest/efficientdet_lite0.tflite"}

def _model(key: str) -> str:
    p = CACHE / Path(URLS[key]).name
    if not p.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URLS[key], p)
    return str(p)

def track(path: str, fps: float = 2.0, max_side: int = 640) -> dict:
    face = vision.FaceDetector.create_from_options(vision.FaceDetectorOptions(
        base_options=BaseOptions(model_asset_path=_model("face")), min_detection_confidence=0.5))
    obj = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
        base_options=BaseOptions(model_asset_path=_model("obj")), score_threshold=0.4, category_allowlist=["person"], max_results=4))
    # one sequential decode at the sampling rate (seeking per sample was ~0.35 s each on 1080p h264)
    import json, subprocess, numpy as np
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                    "-of", "json", path], capture_output=True, text=True, check=True).stdout)["streams"][0]
    sc = max_side / max(pr["width"], pr["height"]); W, H = int(pr["width"] * sc) // 2 * 2, int(pr["height"] * sc) // 2 * 2
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={fps},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            stdout=subprocess.PIPE)
    out = []; k = 0; size = W * H * 3
    norm = lambda b: dict(x=round(b.origin_x / W, 4), y=round(b.origin_y / H, 4), w=round(b.width / W, 4), h=round(b.height / H, 4))
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.frombuffer(buf, np.uint8).reshape(H, W, 3))
        faces = [dict(**norm(d.bounding_box), score=round(d.categories[0].score, 3)) for d in face.detect(img).detections]
        people = [dict(**norm(d.bounding_box), score=round(d.categories[0].score, 3)) for d in obj.detect(img).detections]
        out.append(dict(t=round(k / fps, 2), faces=faces, people=people)); k += 1
    proc.wait()
    return dict(fps=fps, samples=out)
