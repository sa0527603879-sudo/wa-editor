"""Media index: one JSON per source with probe, ASR words, shots, faces/people, loudness.
Usage: python3 -m editor.index.build <video> <out.json> [lang]"""
import json, subprocess, sys, time

def probe(path: str) -> dict:
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
                                  capture_output=True, text=True, check=True).stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video" and s.get("disposition", {}).get("attached_pic", 0) == 0), None)
    has_audio = any(s["codec_type"] == "audio" for s in d["streams"])
    if v is None:  # audio-only source (podcast)
        return dict(duration=round(float(d["format"]["duration"]), 2), width=0, height=0, fps=0.0, has_audio=has_audio, audio_only=True)
    num, den = map(int, v.get("avg_frame_rate", "25/1").split("/"))
    return dict(duration=round(float(d["format"]["duration"]), 2), width=v["width"], height=v["height"],
                fps=round(num / den, 3) if den else 25.0, has_audio=has_audio)

def build(path: str, lang: str | None = None, out: str | None = None) -> dict:
    """Stages are cached in the output file as they finish, so an interrupted run resumes instead of
    repeating a 20-minute ASR pass."""
    import os
    from editor.index import asr, shots, vision, audio
    idx = json.loads(open(out).read()) if out and os.path.exists(out) else dict(source=path, probe=probe(path), timings={})
    ao = idx["probe"].get("audio_only")
    for name, fn in (("asr", lambda: asr.transcribe(path, lang)), ("audio", lambda: audio.loudness(path)),
                     ("shots", lambda: [] if ao else shots.shots(path)), ("vision", lambda: dict(fps=0, samples=[]) if ao else vision.track(path))):
        if name in idx:
            continue
        t = time.time(); idx[name] = fn(); idx["timings"][name] = round(time.time() - t, 1)
        if out:
            open(out + ".tmp", "w").write(json.dumps(idx, ensure_ascii=False)); os.replace(out + ".tmp", out)
        print(name, idx["timings"][name], "s", flush=True)
    return idx

if __name__ == "__main__":
    src, out = sys.argv[1], sys.argv[2]
    idx = build(src, sys.argv[3] if len(sys.argv) > 3 else None, out)
    print(out, idx["timings"], len(idx["asr"]["words"]), "words", len(idx["shots"]), "shots")
