"""Edit Decision List: the portable, model-independent project format.
Everything about an edit lives here as data, so any planner model (Claude,
Gemini, a future one) can produce it and the renderer executes it blindly."""
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, model_validator

class Segment(BaseModel):
    source_start: float = Field(ge=0)
    source_end: float = Field(gt=0)
    speed: float = Field(default=1.0, gt=0.2, le=4.0)

class Caption(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(min_length=1)
    style: str = "phrase"  # style name from prefs/style-templates
    animate: Optional[str] = None  # None | "pop": scale-in entrance
    emphasis: Optional[str] = None  # one word from the caption text, highlighted

class Overlay(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(min_length=1)
    position: Literal["top-right", "top-left", "center", "bottom", "lower-third"] = "top-right"
    animate: bool = True  # fade+slide entrance via libass transforms

class Zoom(BaseModel):
    """Punch-in: jumps to 1+amount at start, eases back to 1.0 over duration."""
    start: float = Field(ge=0)
    duration: float = Field(default=0.6, gt=0.1, le=3.0)
    amount: float = Field(default=0.08, gt=0, le=0.25)

class SfxPlacement(BaseModel):
    sfx_id: str
    at: float = Field(ge=0)
    gain_db: float = 0.0

class AudioPlan(BaseModel):
    music_id: Optional[str] = None
    music_gain_db: float = -18.0  # ducked under speech by default
    duck_under_speech: bool = True
    sfx: List[SfxPlacement] = []

class EditDecisionList(BaseModel):
    version: int = 1
    project_id: str
    segments: List[Segment] = Field(min_length=1)
    captions: List[Caption] = []
    overlays: List[Overlay] = []
    zooms: List[Zoom] = []
    audio: AudioPlan = AudioPlan()
    target_width: int = 1080
    target_height: int = 1920
    fps: int = 30

    @model_validator(mode="after")
    def check_ranges(self):
        for s in self.segments:
            if s.source_end <= s.source_start:
                raise ValueError("segment end must exceed start")
        for c in self.captions:
            if c.end <= c.start:
                raise ValueError(f"caption end<=start: {c.text[:20]}")
        for o in self.overlays:
            if o.end <= o.start:
                raise ValueError(f"overlay end<=start: {o.text[:20]}")
        return self

    @property
    def expected_duration(self) -> float:
        return sum((s.source_end - s.source_start) / s.speed for s in self.segments)

    def source_to_output(self, t: float):
        """Map a source-time to output-time across cut/speed segments; None if
        the time falls in a removed region."""
        acc = 0.0
        for s in self.segments:
            if s.source_start <= t <= s.source_end:
                return acc + (t - s.source_start) / s.speed
            acc += (s.source_end - s.source_start) / s.speed
        return None

    def _clip_to_segments(self, a: float, b: float):
        """Overlap of [a,b] with kept segments as (first_start, last_end), else None."""
        ov = [(max(a, s.source_start), min(b, s.source_end)) for s in self.segments]
        ov = [(x, y) for x, y in ov if y > x]
        if not ov:
            return None
        return (ov[0][0], ov[-1][1])

    def remap_to_output(self):
        """Rewrite caption/overlay/sfx times from source-time to output-time.
        Items landing fully inside removed regions are dropped."""
        def remap(items):
            kept = []
            for it in items:
                st, en = self.source_to_output(it.start), self.source_to_output(it.end)
                if st is None or en is None:
                    # partially kept: clamp into the kept region instead of dropping
                    clipped = self._clip_to_segments(it.start, it.end)
                    if clipped is None:
                        continue
                    if st is None:
                        st = self.source_to_output(clipped[0])
                    if en is None:
                        en = self.source_to_output(clipped[1])
                if st is None or en is None or en <= st:
                    continue
                it.start, it.end = st, en
                kept.append(it)
            return kept
        self.captions = remap(self.captions)
        self.overlays = remap(self.overlays)
        self.audio.sfx = [x for x in self.audio.sfx if (m := self.source_to_output(x.at)) is not None and not setattr(x, "at", m)]
        return self
