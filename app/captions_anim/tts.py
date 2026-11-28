"""Autonomous Hebrew narration (no API key, no cost). Engines in order; the caller verifies each take with ASR
(align_report) and falls through to the next engine on a mismatch. The script is intended wording, not proof of speech.
edge: Microsoft Edge online voices via the edge-tts package (unofficial endpoint, may change); gtts: Google Translate TTS
(unofficial); piper: offline CC BY 4.0 model (weak, attribution required)."""
import os, re, subprocess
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
    g = os.environ.get("ANIM_VOICE_GENDER")  # male | female | duet (set by the bot from the request)
    free = FREE if g != "female" else "edge:he-IL-HilaNeural,edge:he-IL-AvriNeural,gtts,piper"
    if g == "male": free = "edge:he-IL-AvriNeural,edge:he-IL-HilaNeural,gtts,piper"
    from . import gemini_tts as G
    gem = f"gemini:gemini-3.8-flash-tts:{G.MALE if g == 'male' else G.FEMALE}"
    return ([gem] if on else []) + free.split(",")
ENGINES = engines()
LABELS = {"גבר": "m", "גברי": "m", "איש": "m", "אישה": "f", "אשה": "f", "נשי": "f"}
def parse(script):
    """Turns of a script: lines 'גבר: ...' / 'אישה: ...' -> [(m|f, text)]; plain text -> [(None, text)]."""
    turns = []
    for ln in script.splitlines():
        m = re.match(r"^\s*(גבר|גברי|איש|אישה|אשה|נשי)\s*:\s*(.+?)\s*$", ln)
        if m: turns.append((LABELS[m.group(1)], m.group(2)))
        elif ln.strip(): turns.append((turns[-1][0] if turns else None, ln.strip()))
    return turns or [(None, script.strip())]
def clean(script):
    """Spoken/caption text without speaker labels."""
    return " ".join(t for _, t in parse(script))
def is_duet(script):
    return {s for s, _ in parse(script)} >= {"m", "f"}

def _wav(src, dst):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-ar", "24000", "-ac", "1", dst], check=True)

def synth(engine, script, out_wav):
    """Writes out_wav (mono wav). Raises on failure. Returns a log label."""
    kind, _, arg = engine.partition(":")
    tmp = out_wav + ".src"
    if is_duet(script):
        turns = parse(script)
        if kind == "gemini":
            from . import gemini_tts as G
            model = arg.partition(":")[0]
            lines = "\n".join(("Man: " if s == "m" else "Woman: ") + t for s, t in turns)
            return G.synth(model, None, lines, out_wav, duet={"Man": G.MALE, "Woman": G.FEMALE})
        if kind == "edge":  # two voices, one edge call per turn, joined
            parts = []
            for i, (s, t) in enumerate(turns):
                v = "he-IL-AvriNeural" if s == "m" else "he-IL-HilaNeural"
                f = f"{tmp}.{i}.mp3"
                subprocess.run([f"{TTS2}/edge-tts", "--voice", v, "--text", t, "--write-media", f], check=True, capture_output=True, timeout=90)
                parts.append(f)
            cmd = ["ffmpeg", "-loglevel", "error", "-y"] + sum([["-i", f] for f in parts], []) + [
                "-filter_complex", "".join(f"[{i}:a]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1,aresample=24000", "-ac", "1", out_wav]
            subprocess.run(cmd, check=True)
            return "edge-tts duet Avri+Hila"
        raise ValueError("duet unsupported: " + engine)  # gtts/piper have one voice; fall through to a duet-capable engine
    script = clean(script)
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
