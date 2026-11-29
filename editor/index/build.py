"""Media index: one JSON per source with probe, ASR words, shots, faces/people, loudness.
Usage: python3 -m editor.index.build <video> <out.json> [lang]"""
import json, subprocess, sys, time

def probe(path: str) -> dict:
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
                                  capture_output=True, text=True, check=True).stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    num, den = map(int, v.get("avg_frame_rate", "25/1").split("/"))
    return dict(duration=round(float(d["format"]["duration"]), 2), width=v["width"], height=v["height"],
                fps=round(num / den, 3) if den else 25.0, has_audio=any(s["codec_type"] == "audio" for s in d["streams"]))

def build(path: str, lang: str | None = None) -> dict:
    from editor.index import asr, shots, vision, audio
    idx = dict(source=path, probe=probe(path), timings={})
    for name, fn in (("asr", lambda: asr.transcribe(path, lang)), ("shots", lambda: shots.shots(path)),
                     ("vision", lambda: vision.track(path)), ("audio", lambda: audio.loudness(path))):
        t = time.time(); idx[name] = fn(); idx["timings"][name] = round(time.time() - t, 1)
    return idx

if __name__ == "__main__":
    src, out = sys.argv[1], sys.argv[2]
    idx = build(src, sys.argv[3] if len(sys.argv) > 3 else None)
    open(out, "w").write(json.dumps(idx, ensure_ascii=False))
    print(out, idx["timings"], len(idx["asr"]["words"]), "words", len(idx["shots"]), "shots")
