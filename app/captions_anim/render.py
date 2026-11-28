"""Render a story scene + word-synced Hebrew captions + narration into an MP4.
Chunked: render_part() writes a frame range to a video-only file, assemble() joins parts and muxes audio.
CLI: python -m app.captions_anim.render all WORDS.json SPEC.json AUDIO.wav OUT.mp4 DUR
     python -m app.captions_anim.render part WORDS.json SPEC.json DUR A B OUT.mp4
     python -m app.captions_anim.render join OUT.mp4 AUDIO.wav PART1.mp4 PART2.mp4 ..."""
import json, subprocess, sys, tempfile, os
from . import story, kinetic, journey, words as C, spec as SP
SCENES = {"story": story, "kinetic": kinetic, "journey": journey}
FPS = 30; BAND_Y = 1360

def _ctx(words_json, spec_json, dur):
    words = json.load(open(words_json)); spec = json.load(open(spec_json))
    return words, C.group_words(words), SP.resolve(spec, words, dur), spec

def render_part(words_json, spec_json, dur, a, b, out):
    words, groups, T, spec = _ctx(words_json, spec_json, dur)
    scene = SCENES[spec["scene"]]
    pr = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for i in range(a, b):
        t = i / FPS
        im = scene.frame(t, {"t": T, "palette": spec.get("palette", {})}).convert("RGBA")
        im.alpha_composite(C.draw_frame(groups, t), (0, BAND_Y))
        pr.stdin.write(im.convert("RGB").tobytes())
    pr.stdin.close(); pr.wait()
    if pr.returncode: raise RuntimeError("ffmpeg failed")

def _chunk(args):
    return render_part(*args)

def render_video(words_json, spec_json, audio, out, dur, workers=None, chunk=90):
    """Parallel render: frame chunks across processes, then join with audio."""
    from multiprocessing import Pool
    n = int(dur * FPS); d = tempfile.mkdtemp(prefix="anim-")
    jobs = [(words_json, spec_json, dur, a, min(a + chunk, n), os.path.join(d, f"p{a:05d}.mp4")) for a in range(0, n, chunk)]
    with Pool(workers or os.cpu_count() or 1) as p: p.map(_chunk, jobs)
    join(out, audio, [j[5] for j in jobs])
    for j in jobs: os.unlink(j[5])
    os.rmdir(d)

def join(out, audio, parts):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts)); lst = f.name
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", audio, "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "160k", "-shortest", out], check=True)
    finally: os.unlink(lst)

if __name__ == "__main__":
    c = sys.argv[1]
    if c == "part": render_part(sys.argv[2], sys.argv[3], float(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]), sys.argv[7])
    elif c == "all": render_video(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], float(sys.argv[6]))
    elif c == "join": join(sys.argv[2], sys.argv[3], sys.argv[4:])
