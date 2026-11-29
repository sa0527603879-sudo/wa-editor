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
    cap = cv2.VideoCapture(path); dur = cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 25)
    out = []; t = 0.0
    while t < dur:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]; sc = max_side / max(h, w)
        small = cv2.resize(frame, (int(w * sc), int(h * sc)))
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
        H, W = small.shape[:2]
        norm = lambda b: dict(x=round(b.origin_x / W, 4), y=round(b.origin_y / H, 4), w=round(b.width / W, 4), h=round(b.height / H, 4))
        faces = [dict(**norm(d.bounding_box), score=round(d.categories[0].score, 3)) for d in face.detect(img).detections]
        people = [dict(**norm(d.bounding_box), score=round(d.categories[0].score, 3)) for d in obj.detect(img).detections]
        out.append(dict(t=round(t, 2), faces=faces, people=people))
        t += 1.0 / fps
    return dict(fps=fps, samples=out)
