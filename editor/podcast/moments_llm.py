"""LLM moment miner. The model sees the whole talk as numbered sentences with timestamps and returns reel
candidates as sentence ranges (so cuts land on sentence boundaries and all on-screen speech stays verbatim).
The hook title is authored by the model (it is a title, not a caption) and is marked as such."""
from pydantic import BaseModel, Field
from editor.podcast.moments_heuristic import sentences
from editor.llm import client

class Moment(BaseModel):
    first_sentence: int = Field(description="index of the first sentence of the clip")
    last_sentence: int = Field(description="index of the last sentence of the clip (inclusive)")
    hook_title: str = Field(description="on-screen hook, max 8 words, in the talk's language, no clickbait lies")
    why: str = Field(description="one sentence: why a stranger would stop scrolling and watch to the end")
    standalone: int = Field(description="1-5: understandable with zero context")
    payoff: int = Field(description="1-5: does the clip end on a resolution, punchline or insight")
    energy: str = Field(description="calm | building | high")
    suggested_language: str = Field(description="one of: editorial-clean, bold-social, documentary-serif, tech-precise")

class Moments(BaseModel):
    summary: str = Field(description="2-3 sentences: what the talk is about and its arc")
    moments: list[Moment]

SYSTEM = """You are a senior short-form video editor who turns long talks and podcasts into reels.
You select clips the way a professional would: a clip must open on a line that makes a stranger stop scrolling,
must be understandable without the rest of the talk, and must end on a payoff (a resolution, a surprising fact,
a punchline or a clear insight), never mid-thought.
Rules:
- Use sentence indexes exactly as given. A clip is a contiguous range of sentences.
- Target length {min_s}-{max_s} seconds (timestamps are in seconds). Clips must not overlap.
- Do not start on a sentence that depends on earlier context (dangling "this", "it", "so", "and").
- Prefer moments with story, stakes, surprise, strong opinion, humour or a concrete how-to.
- Spread across the talk only if quality allows; quality beats coverage.
- hook_title: max 8 words, same language as the talk, truthful to the clip, not a copy of the first sentence.
Return the {n} best clips, best first."""

def transcript_block(S) -> str:
    return "\n".join(f"[{i}] ({s['s']:.1f}-{s['e']:.1f}) {s['text']}" for i, s in enumerate(S))

def mine(idx: dict, lang: str, model: str, cap_usd: float, n: int = 6, min_s: int = 22, max_s: int = 55, effort: str | None = None,
         label="moments", feedback: str = "", request: str = ""):
    """feedback: editor.feedback.store.as_prompt() (owner ratings/comments on past reels); request: the owner's own
    words for this job. Both are optional; without them the prompt is exactly the original one (bake-off comparable)."""
    S = sentences(idx)
    system = SYSTEM.format(min_s=min_s, max_s=max_s, n=n)
    if feedback:
        system += "\n\n" + feedback
    if request.strip():
        system += f"\n\nTHE OWNER'S REQUEST FOR THIS EPISODE (follow it where it does not break the rules above): {request.strip()[:600]}"
    user = f"Language: {lang}\nDuration: {idx['probe']['duration']:.0f} s\n\nTRANSCRIPT (index, start-end seconds, sentence):\n{transcript_block(S)}"
    parsed, meta = client.call(label, model, system, user, Moments, cap_usd, max_tokens=6000, effort=effort)
    out = []
    for m in parsed.moments:
        a, b = m.first_sentence, m.last_sentence
        if not (0 <= a <= b < len(S)):
            continue  # invalid range: dropped, counted by the caller
        out.append(dict(a=a, b=b, s=S[a]["s"], e=S[b]["e"], i0=S[a]["i0"], i1=S[b]["i1"], hook_text=m.hook_title, hook_authored=True,
                        first_sentence_text=S[a]["text"], last_sentence_text=S[b]["text"], text=" ".join(x["text"] for x in S[a:b + 1]),
                        why=m.why, standalone=m.standalone, payoff=m.payoff, energy=m.energy, language=m.suggested_language))
    return dict(model=model, summary=parsed.summary, moments=out, returned=len(parsed.moments), valid=len(out), meta=meta)
