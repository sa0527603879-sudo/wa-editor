"""Word timestamps via faster-whisper (bot venv). usage: python -m app.captions_anim.transcribe_cli AUDIO OUT.json"""
import json, sys
from faster_whisper import WhisperModel
m = WhisperModel("ivrit-ai/whisper-large-v3-ct2", device="cpu", compute_type="int8", cpu_threads=3)
segs, _ = m.transcribe(sys.argv[1], language="he", word_timestamps=True)
json.dump([{"w": x.word.strip(), "s": round(x.start, 3), "e": round(x.end, 3)} for s in segs for x in s.words], open(sys.argv[2], "w"), ensure_ascii=False)
