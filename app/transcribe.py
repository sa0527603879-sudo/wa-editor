"""Hebrew-first transcription. Model is configurable (default: ivrit-ai Hebrew
finetune). Runs locally on the server, no per-minute API cost."""
from pathlib import Path
from dataclasses import dataclass, field

@dataclass
class Segment:
    start: float
    end: float
    text: str

@dataclass
class Transcript:
    language: str
    segments: list = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(s.text.strip() for s in self.segments)

_model = None

def transcribe(audio_path: Path, model_name: str, compute_type: str = "int8") -> Transcript:
    global _model
    from faster_whisper import WhisperModel
    if _model is None or _model.model.model_path != model_name:
        _model = WhisperModel(model_name, device="cpu", compute_type=compute_type)
    segments, info = _model.transcribe(str(audio_path), vad_filter=True)
    segs = [Segment(start=s.start, end=s.end, text=s.text) for s in segments]
    return Transcript(language=info.language, segments=segs)
