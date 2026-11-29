"""Hebrew word-level ASR (ivrit-ai whisper-large-v3 ct2, local CPU). Usage: asr.py clip.mp4 out.json"""
import sys, json, time, subprocess, tempfile, os, wave
import numpy as np
from faster_whisper import WhisperModel
clip, out = sys.argv[1:3]; wav = tempfile.mktemp(suffix=".wav")
subprocess.run(["ffmpeg","-v","error","-y","-i",clip,"-ac","1","-ar","16000",wav], check=True)
t = time.time(); m = WhisperModel("/opt/exp-editor/asr/ivrit-turbo-ct2", device="cpu", compute_type="int8", cpu_threads=1)
with wave.open(wav) as wf: audio = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32)/32768.0
segs, info = m.transcribe(audio, language="he", word_timestamps=True, beam_size=1, vad_filter=True)
words = [dict(w=w.word.strip(), s=round(w.start,2), e=round(w.end,2), p=round(w.probability,2)) for s in segs for w in s.words]
json.dump(words, open(out,"w"), ensure_ascii=False); os.remove(wav)
print(len(words), "words", round(time.time()-t,1), "s;", " ".join(w["w"] for w in words)[:400])
