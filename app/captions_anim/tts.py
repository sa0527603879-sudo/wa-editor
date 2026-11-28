"""Autonomous Hebrew narration (no API key, no cost). Engines in order; the caller verifies each take with ASR
(align_report) and falls through to the next engine on a mismatch. The script is intended wording, not proof of speech.
edge: Microsoft Edge online voices via the edge-tts package (unofficial endpoint, may change); gtts: Google Translate TTS
(unofficial); piper: offline CC BY 4.0 model (weak, attribution required)."""
import os, subprocess
TTS2 = os.environ.get("ANIM_TTS2_BIN", "/opt/wa-tts2-venv/bin")
PIPER = os.environ.get("ANIM_PIPER", "/opt/wa-tts-venv/bin/piper")
VOICE = os.environ.get("ANIM_VOICE", "/opt/wa-tts-models/he_IL-noa-medium.onnx")
FREE = "edge:he-IL-AvriNeural,edge:he-IL-HilaNeural,gtts,piper"
GEMINI_DEFAULT = "gemini:gemini-3.8-flash-tts:Kore"
def engines():
    """ANIM_TTS_ORDER wins. Otherwise Gemini first when its guard env is set (key, approval flag, cap), else the free voices;
    a failed or capped Gemini call falls through to the free voices."""
    o = os.environ.get("ANIM_TTS_ORDER")
    if o: return [e for e in o.split(",") if e]
    on = os.environ.get("GEMINI_TTS_APPROVED") == "1" and os.environ.get("GEMINI_API_KEY") and float(os.environ.get("GEMINI_TTS_TOTAL_CAP_USD", "0") or 0) > 0
    return ([GEMINI_DEFAULT] if on else []) + FREE.split(",")
ENGINES = engines()

def _wav(src, dst):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-ar", "24000", "-ac", "1", dst], check=True)

def synth(engine, script, out_wav):
    """Writes out_wav (mono wav). Raises on failure. Returns a log label."""
    kind, _, arg = engine.partition(":")
    tmp = out_wav + ".src"
    if kind == "gemini":
        from . import gemini_tts
        model, _, voice = arg.partition(":")
        return gemini_tts.synth(model, voice or "Kore", script, out_wav)
    if kind == "edge":
        subprocess.run([f"{TTS2}/edge-tts", "--voice", arg, "--text", script, "--write-media", tmp + ".mp3"], check=True, capture_output=True, timeout=90)
        _wav(tmp + ".mp3", out_wav)
    elif kind == "gtts":
        subprocess.run([f"{TTS2}/gtts-cli", "-l", "iw", script, "-o", tmp + ".mp3"], check=True, capture_output=True, timeout=60)
        _wav(tmp + ".mp3", out_wav)
    elif kind == "piper":
        subprocess.run([PIPER, "-m", VOICE, "-f", out_wav], input=script.encode(), check=True, capture_output=True, timeout=120)
    else:
        raise ValueError(engine)
    return {"edge": f"edge-tts {arg}", "gtts": "gtts (Google Translate TTS)", "piper": "piper-he-noa (draft, CC BY 4.0)"}[kind]
