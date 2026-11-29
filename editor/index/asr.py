"""Word-level ASR with faster-whisper. Hebrew uses the ivrit-ai turbo fine-tune; other languages use
large-v3-turbo. Returns words with start/end/probability; never invents text."""
from functools import lru_cache
from faster_whisper import WhisperModel

MODELS = {"he": "ivrit-ai/whisper-large-v3-turbo-ct2", "default": "large-v3-turbo"}

@lru_cache(maxsize=2)
def _model(name: str, threads: int) -> WhisperModel:
    return WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=threads)

def transcribe(path: str, lang: str | None = None, threads: int = 4) -> dict:
    model = _model(MODELS.get(lang or "", MODELS["default"]), threads)
    segs, info = model.transcribe(path, language=lang, word_timestamps=True, vad_filter=True, beam_size=1,
                                  condition_on_previous_text=False)
    words, segments = [], []
    for s in segs:
        ws = [dict(w=w.word.strip(), s=round(w.start, 2), e=round(w.end, 2), p=round(w.probability, 3)) for w in (s.words or []) if w.word.strip()]
        if ws:
            segments.append(dict(s=round(s.start, 2), e=round(s.end, 2), i0=len(words), i1=len(words) + len(ws), text=s.text.strip()))
            words.extend(ws)
    mean_p = sum(w["p"] for w in words) / len(words) if words else 0.0
    return dict(language=info.language, language_probability=round(info.language_probability, 3),
                model=MODELS.get(lang or "", MODELS["default"]), words=words, segments=segments, mean_word_p=round(mean_p, 3))
