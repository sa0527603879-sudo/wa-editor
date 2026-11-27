"""Private bot workflow: request + narration script (+ optional audio) -> finished MP4 in a work dir.
Steps run in their own venvs: TTS (piper, only when no audio is supplied), word timing (bot venv, whisper),
spelling from the script (the script is what was spoken), plan -> spec, parallel render + mux.
Nothing is sent anywhere; the caller decides what to do with the file."""
import json, os, subprocess, sys
from . import planner, words as C, spec as SP
BOT_PY = os.environ.get("ANIM_BOT_PY", "/opt/wa-editor/.venv/bin/python")
RENDER_PY = os.environ.get("ANIM_RENDER_PY", "/opt/wa-render-venv/bin/python")
PIPER = os.environ.get("ANIM_PIPER", "/opt/wa-tts-venv/bin/piper")
VOICE = os.environ.get("ANIM_VOICE", "/opt/wa-tts-models/he_IL-noa-medium.onnx")
CWD = os.environ.get("ANIM_CWD", "/opt/wa-editor")

def _dur(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                capture_output=True, text=True, check=True).stdout)

def make_video(request, script, workdir, audio=None, spec=None):
    os.makedirs(workdir, exist_ok=True); j = lambda n: os.path.join(workdir, n)
    log = {"tts": "supplied" if audio else "piper-he-noa (draft, CC BY 4.0)"}
    if not audio:
        audio = j("narration.wav")
        subprocess.run([PIPER, "-m", VOICE, "-f", audio], input=script.encode(), check=True, capture_output=True)
    subprocess.run([BOT_PY, "-m", "app.captions_anim.transcribe_cli", audio, j("asr.json")], check=True, cwd=CWD)
    asr = json.load(open(j("asr.json")))
    rep = C.align_report(asr, script)
    log["audio_vs_script"] = rep
    log["captions_verified_exact"] = bool(rep["ok"])  # False: narration differs from script; do not call captions exact
    words = C.align_correct(asr, script) if rep["ok"] else asr  # on mismatch show what was HEARD, never the intended text
    json.dump(words, open(j("words.json"), "w"), ensure_ascii=False)
    dur = _dur(audio) + 0.3
    spec = spec or planner.plan_offline(request, script)
    try:
        SP.resolve(spec, words, dur)  # validate before the expensive render
    except SP.SpecError as e:
        if rep["ok"]: raise
        log.update(error=f"spec anchors not found in what was heard: {e}", out=None)  # audio defect: no render
        json.dump(log, open(j("log.json"), "w"), ensure_ascii=False); return log
    json.dump(spec, open(j("spec.json"), "w"), ensure_ascii=False)
    out = j("out.mp4")
    subprocess.run([RENDER_PY, "-m", "app.captions_anim.render", "all", j("words.json"), j("spec.json"), audio, out, str(dur)],
                   check=True, cwd=CWD)
    log.update(duration=dur, words=len(words), scene=spec["scene"], out=out)
    json.dump(log, open(j("log.json"), "w"), ensure_ascii=False)
    return log

if __name__ == "__main__":
    print(json.dumps(make_video(sys.argv[1], open(sys.argv[2]).read().strip(), sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None), ensure_ascii=False))
