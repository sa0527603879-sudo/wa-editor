"""Shot boundaries with PySceneDetect's AdaptiveDetector (robust to camera motion)."""
from scenedetect import detect, AdaptiveDetector

def shots(path: str) -> list[dict]:
    scenes = detect(path, AdaptiveDetector(), show_progress=False)
    return [dict(s=round(a.get_seconds(), 2), e=round(b.get_seconds(), 2)) for a, b in scenes]
