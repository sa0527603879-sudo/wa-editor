from app.captions_anim.scene import frame, W, H
def test_scene_frame_size_and_motion():
    spec = {"beats": [{"t": 0, "v": 0.3}]}
    a, b = frame(0.2, spec), frame(0.6, spec)
    assert a.size == (W, H) and a.tobytes() != b.tobytes()
