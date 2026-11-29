"""Capability cards: the Director's vocabulary, organised by MEANING rather than by library names.
Each card answers: what does it say, what style does it belong to, how strong is it (0 calm .. 3 loud),
which content does it fit, when to avoid it, and how the engine does it. Writes design/capabilities.json.
Status: in-engine = wired into Reel.jsx and the builder; verified = renders in our engine (lab), not wired yet;
planned = chosen from an adopted open-source project, not integrated yet.
Run: python3 design/capabilities.py"""
import json
from pathlib import Path

R = Path(__file__).resolve().parent

def card(id, kind, name, says, feel, intensity, fit, avoid, how, status, motif=None, preview=None, source=None):
    return dict(id=id, kind=kind, name=name, says=says, feel=feel, intensity=intensity, fit=fit, avoid=avoid, how=how,
                status=status, motif=motif, preview=preview, source=source)

C = [
 # ---- looks: the grade sets the emotional temperature of the whole piece
 card("look-soft-matte", "look", "Soft matte", "quiet confidence; nothing shouts", ["premium", "calm", "warm", "editorial"], 0,
      ["interviews", "wellness", "design", "thought leadership"], ["action", "comedy"],
      "language look: contrast 0.94, saturation 0.86, temperature +0.06, lifted blacks, grain 0.035", "in-engine", "matte", "styles/luxury-minimal"),
 card("look-punchy", "look", "Punchy saturated", "energy and immediacy", ["energetic", "bold", "social", "bright"], 3,
      ["viral clips", "tech takes", "motivation", "comedy"], ["grief", "serious news", "luxury"],
      "language look: contrast 1.12, saturation 1.16, vibrance +0.15", "in-engine", "pop", "styles/viral-bold"),
 card("look-teal-warm", "look", "Teal and warm, crushed blacks", "this is a story, not a recording", ["cinematic", "dramatic", "moody"], 2,
      ["storytelling", "documentary", "history", "brand films"], ["bright product demos", "kids"],
      "language look: temperature -0.05, blacks -0.08, shadows -0.1, grain 0.09, vignette 0.38", "in-engine", "film", "styles/cinematic"),
 card("look-bw-contrast", "look", "Black and white, hard contrast", "memory, gravity, a quote that matters", ["cinematic", "serious", "timeless"], 2,
      ["flashbacks", "quotes", "history"], ["colourful products", "food"], "@remotion/effects grayscale + curves", "verified", "film", "effects/grayscale"),
 card("look-duotone", "look", "Brand duotone", "graphic, designed, owned by a brand", ["graphic", "bold", "branded"], 2,
      ["title cards", "B-roll in a brand palette", "ads"], ["faces in long talking shots"], "@remotion/effects duotone with the accent pair", "verified", "print", "effects/duotone"),
 # ---- texture
 card("tex-grain", "texture", "Film grain", "organic, shot on film; glues graded footage together", ["cinematic", "warm", "premium"], 1,
      ["any graded look"], ["screen recordings with small text"], "look.grain 0.03-0.1, animated seed per frame", "in-engine", "film", "effects/noise"),
 card("tex-paper", "texture", "Paper", "handmade, editorial print", ["editorial", "warm", "crafted"], 1, ["title cards", "quotes"], ["fast social edits"],
      "@remotion/effects paper on card backgrounds", "verified", "print", "effects/paper"),
 card("tex-scanlines", "texture", "Scanlines", "screens, retro tech", ["retro", "tech", "playful"], 2, ["gaming", "retro computing"], ["luxury", "serious"],
      "@remotion/effects scanlines, brief accents only", "verified", "glitch", "effects/scanlines"),
 # ---- optics
 card("opt-vignette", "optics", "Vignette", "look here; a lens, not a camera phone", ["cinematic", "premium", "calm"], 0, ["almost everything at low amount"], ["already dark footage"],
      "look.vignette 0.1-0.4", "in-engine", "film", "effects/vignette"),
 card("opt-light-leak", "optics", "Light leak", "warmth, memory, a new chapter opens", ["cinematic", "warm", "nostalgic"], 2, ["openings", "chapter changes", "music beats"], ["corporate explainers"],
      "fx {kind: light-leak} on intro or a chapter cut, ~1.5 s", "in-engine", "light", "effects/light-leak"),
 card("opt-film-burn", "optics", "Film burn", "the reel ends, a memory burns out", ["cinematic", "nostalgic", "dramatic"], 2, ["scene changes in nostalgic pieces", "endings"], ["tech", "news"],
      "fx {kind: film-burn}", "in-engine", "film", "effects/film-burn"),
 card("opt-zoom-blur", "optics", "Zoom blur hit", "impact; this word lands", ["energetic", "bold", "social"], 3, ["punch-ins on stressed words", "beat drops"], ["calm or sad moments"],
      "fx impact with zoom_blur 20-30 px for 0.2 s, paired with a punch-in", "in-engine", "impact", "effects/zoom-blur"),
 card("opt-chromatic", "optics", "Colour fringing hit", "a jolt, digital energy", ["energetic", "tech", "edgy"], 3, ["impact frames"], ["luxury", "constant use"],
      "fx impact with chromatic 6-10 px for 0.2 s", "in-engine", "impact", "effects/chromatic-aberration"),
 card("opt-glow", "optics", "Bloom", "dreamy or heroic light", ["dreamy", "heroic", "soft"], 2, ["title cards", "highlights", "music"], ["interviews"],
      "@remotion/effects glow on highlights", "verified", "light", "effects/glow"),
 card("opt-progressive-blur", "optics", "Progressive blur under text", "readable text without a dark box", ["premium", "clean", "editorial"], 1, ["captions over busy footage"], [],
      "@remotion/effects linear-progressive-blur on the lower band", "verified", "glass", "effects/linear-progressive-blur"),
 card("opt-lens-blur", "optics", "Shallow focus plate", "background recedes, the message comes forward", ["cinematic", "premium"], 1, ["title over footage", "quotes"], [],
      "@remotion/effects lens-blur on a background copy", "verified", "glass", "effects/lens-blur"),
 # ---- camera
 card("cam-drift", "camera", "Slow drift", "alive but calm", ["calm", "premium"], 0, ["talking heads", "portraits"], [], "zoom.style drift, +3-4 % over the shot", "in-engine", None),
 card("cam-push", "camera", "Slow push-in", "tension builds, lean in", ["cinematic", "dramatic"], 1, ["story beats", "reveals"], ["comedy timing"], "zoom.style push, +5-9 % over the shot", "in-engine", None),
 card("cam-punch", "camera", "Punch-in on the word", "emphasis with the cut's energy", ["energetic", "social", "bold"], 3, ["viral", "opinions", "punchlines"], ["documentary"],
      "zoom.style punch on emphasised words, 1 per 4-6 s", "in-engine", "impact"),
 card("cam-ken-burns", "camera", "Ken Burns on stills", "photos come alive", ["documentary", "calm"], 1, ["archive photos", "B-roll stills"], [], "onda ken-burns component (MIT)", "planned", None, None, "onda"),
 card("cam-parallax", "camera", "2.5D parallax", "depth, the photo becomes a place", ["cinematic", "premium"], 2, ["stills", "establishing shots"], ["text-heavy frames"],
      "Depth-Anything-V2-Small depth + three.js displacement", "planned", None, None, "Depth-Anything-V2 (Apache-2.0)"),
 # ---- layouts
 card("lay-track", "layout", "Full-bleed speaker", "intimacy, the person fills the screen", ["direct", "social"], 1, ["talking heads with enough resolution"], ["tiny speaker in a picture-in-picture"],
      "builder: track (crop follows the person, face on the upper third)", "in-engine", None, "styles/viral-bold"),
 card("lay-framed", "layout", "Framed portrait", "editorial restraint; quality over size", ["premium", "editorial", "calm"], 0, ["small or low-res speaker", "luxury"], ["high-energy edits"],
      "builder: framed (speaker card with margins on the ground, title above, caption below)", "in-engine", None, "styles/luxury-minimal"),
 card("lay-stacked", "layout", "Screen over speaker", "show the thing and the person explaining it", ["informative", "cinematic"], 1, ["talks with slides", "screen shares", "tutorials"], ["no screen content"],
      "builder: stacked (content panel top, speaker panel bottom, between letterbox bars)", "in-engine", None, "styles/cinematic"),
 card("lay-fit", "layout", "Whole frame", "nothing cropped: slides, wide shots", ["informative"], 0, ["slides only", "wide shots"], [], "builder: fit", "in-engine", None),
 card("lay-split-speakers", "layout", "Two speakers split", "a conversation, both faces", ["social", "podcast"], 1, ["two-person podcasts"], ["monologue"],
      "split layout driven by active-speaker detection", "planned", None, None, "OpenShorts split_layout (MIT) + LR-ASD"),
 card("lay-letterbox", "layout", "Letterbox bars", "cinema framing; type lives on the bars", ["cinematic"], 1, ["story", "brand film"], ["dense captions"], "look.letterbox 0.08-0.12", "in-engine", "film"),
 # ---- captions
 card("cap-phrase", "caption", "Calm phrase", "subtitle, not graphic; respects the words", ["premium", "calm", "documentary"], 0, ["luxury", "documentary", "interviews"], [],
      "caption.mode phrase, fade, no highlight", "in-engine", None),
 card("cap-karaoke-light", "caption", "Words light up", "follow the voice without noise", ["clean", "editorial"], 1, ["podcasts", "explainers", "audio-only"], [],
      "caption.mode phrase-karaoke, highlight opacity", "in-engine", None, "audio/he_reel_v2_typographic"),
 card("cap-word-pop", "caption", "Word pop", "every word is a beat", ["energetic", "viral", "bold"], 3, ["viral", "hooks", "short punchy speech"], ["slow reflective speech", "luxury"],
      "caption.mode word-pop (spring per word), emphasis words in accent", "in-engine", "pop", "styles/viral-bold"),
 card("cap-accent-karaoke", "caption", "Accent karaoke", "the active word glows in the brand colour", ["social", "bold"], 2, ["podcast highlights"], ["luxury"],
      "caption.highlight accent-fill", "in-engine", "pop"),
 card("cap-cinema", "caption", "Cinema subtitle", "small serif under the picture; the important word leans italic", ["cinematic", "literary"], 1, ["story", "documentary"], ["silent autoplay feeds where text must be big"],
      "caption.position letterbox, emphasis italic", "in-engine", "film", "styles/cinematic"),
 # ---- titles and overlays
 card("ttl-underline", "title", "Hook with a drawn underline", "one clear idea, one accent", ["clean", "editorial"], 1, ["explainers"], [], "title.style underline (default)", "in-engine", None),
 card("ttl-box", "title", "Boxed hook", "stop scrolling: loud, tilted, accent block", ["viral", "bold", "playful"], 3, ["viral hooks"], ["luxury", "grief"], "title.style box", "in-engine", "pop", "styles/viral-bold"),
 card("ttl-card", "title", "Chapter card", "a film starts; dims the picture, hairlines, label", ["cinematic", "premium"], 2, ["openings", "chapters"], ["fast social edits"], "title.style card (+ dim)", "in-engine", "film", "styles/cinematic"),
 card("ttl-whisper", "title", "Whispered label", "small serif title with a tracked label above", ["premium", "calm", "editorial"], 0, ["luxury", "interviews"], [], "title.style whisper", "in-engine", "matte", "styles/luxury-minimal"),
 card("ovl-lower-third", "overlay", "Name bar", "who is speaking, broadcast-grade", ["clean", "editorial"], 0, ["first appearance of a speaker"], ["repeated in every clip"],
      "overlays lower-third (name, accent hairline, role)", "in-engine", None),
 card("ovl-progress", "overlay", "Progress bar", "keep watching, it is short", ["social", "viral"], 2, ["viral clips"], ["luxury", "cinematic"], "ui.progress", "in-engine", "pop"),
 card("ovl-highlight", "overlay", "Marker highlight on a word", "this exact term matters", ["educational", "editorial"], 1, ["explainers", "quotes"], [], "@remotion/rough-notation or onda highlight", "planned", None, None, "onda / @remotion/rough-notation"),
 card("ovl-callout", "overlay", "Callout pointing at something", "look at this part of the screen", ["educational", "tech"], 1, ["screen shares", "products"], [], "onda callout + SAM 2 box", "planned", None, None, "onda (MIT)"),
 card("ovl-text-behind", "overlay", "Text behind the speaker", "magazine cover depth", ["premium", "bold", "editorial"], 2, ["hooks", "covers"], ["busy backgrounds"], "MediaPipe selfie matte + layered title", "planned", None, None, "MediaPipe (Apache-2.0)"),
 # ---- transitions (curated; the full 331 stay available but are not shown to the Director by default)
 card("tr-cut", "transition", "Cut", "the professional default", ["all"], 0, ["everything"], [], "no transition", "in-engine", None),
 card("tr-dip", "transition", "Dip to black", "time passes, a new section", ["calm", "cinematic"], 0, ["section changes"], ["mid-sentence"], "gl FadeColor (black)", "verified", "film", "gl/FadeColor"),
 card("tr-crossfade", "transition", "Soft dissolve", "gentle continuation", ["calm", "premium"], 0, ["B-roll over voice"], ["talking-head jump cuts"], "gl Fade", "verified", None, "gl/Fade"),
 card("tr-whip", "transition", "Whip pan", "fast energy, same topic", ["energetic", "social"], 2, ["fast montages"], ["calm pieces"], "gl WhipPan", "verified", "impact", "gl/WhipPan"),
 card("tr-directional", "transition", "Directional push", "next item, same list", ["clean", "social"], 1, ["lists", "steps"], [], "gl Directional / DirectionalWipe", "verified", None, "gl/Directional"),
 card("tr-crosszoom", "transition", "Cross zoom", "rush into the next idea", ["energetic", "bold"], 2, ["hype", "reveals"], ["luxury"], "gl CrossZoom", "verified", "impact", "gl/CrossZoom"),
 card("tr-dreamy", "transition", "Dreamy wave", "memory, imagination", ["dreamy", "nostalgic"], 2, ["flashbacks"], ["business"], "gl Dreamy", "verified", "light", "gl/Dreamy"),
 card("tr-film-burn", "transition", "Film burn cut", "the reel changes", ["cinematic", "nostalgic"], 2, ["chapter changes"], ["tech"], "gl FilmBurn / FilmDissolve", "verified", "film", "gl/FilmBurn"),
 card("tr-defocus", "transition", "Defocus", "a breath between thoughts", ["cinematic", "premium"], 1, ["section changes"], [], "gl DefocusBlur / BokehDissolve", "verified", "glass", "gl/DefocusBlur"),
 card("tr-page", "transition", "Page curl", "turning a page, a story chapter", ["playful", "editorial"], 2, ["storytelling for kids", "recaps"], ["serious"], "gl InvertedPageCurl", "verified", "print", "gl/InvertedPageCurl"),
 card("tr-glitch", "transition", "Glitch memories", "digital disruption", ["tech", "edgy"], 3, ["tech", "gaming"], ["luxury", "documentary"], "gl GlitchMemories", "verified", "glitch", "gl/GlitchMemories"),
 card("tr-cube", "transition", "Cube turn", "switching sides, playful", ["playful", "social"], 3, ["comparisons", "before/after"], ["serious"], "gl Cube / Remotion cube", "verified", "playful", "gl/Cube"),
]

FEEL_GROUPS = {"premium": ["premium", "calm", "editorial", "matte"], "viral": ["viral", "energetic", "bold", "social", "pop"],
               "cinematic": ["cinematic", "dramatic", "film", "moody", "nostalgic"]}

def search(query_feel, intensity=None, content=None, kind=None, status=("in-engine", "verified"), k=8):
    """Ranked cards for a brief. query_feel: list of feel words; intensity: target 0-3; content: free words."""
    q = set(query_feel); out = []
    for c in C:
        if kind and c["kind"] != kind or c["status"] not in status:
            continue
        s = 2.0 * len(q & set(c["feel"])) + (1.0 if "all" in c["feel"] else 0)
        if intensity is not None:
            s -= 1.2 * abs(c["intensity"] - intensity)
        if content:
            s += 1.5 * sum(any(w in f for f in c["fit"]) for w in content) - 2.5 * sum(any(w in a for a in c["avoid"]) for w in content)
        out.append((round(s, 2), c))
    return [dict(score=s, **c) for s, c in sorted(out, key=lambda x: -x[0])[:k]]

def as_prompt(cards):
    """Compact text for the Director prompt: meaning first, mechanics last."""
    return "\n".join(f"- {c['id']} ({c['kind']}, intensity {c['intensity']}): says \"{c['says']}\"; fits {', '.join(c['fit'][:3])}; "
                     f"avoid: {', '.join(c['avoid'][:2]) or '-'}; how: {c['how']}" for c in cards)

if __name__ == "__main__":
    (R / "capabilities.json").write_text(json.dumps(dict(version=1, cards=C), ensure_ascii=False, indent=1))
    from collections import Counter
    print(len(C), "cards;", dict(Counter(c["status"] for c in C)), dict(Counter(c["kind"] for c in C)))
    for brief in (("premium", ["premium", "calm"], 0, ["interviews"]), ("viral", ["viral", "energetic", "bold"], 3, ["podcast", "viral"]),
                  ("cinematic", ["cinematic", "dramatic"], 2, ["story"])):
        print(f"\n[{brief[0]}]", [c["id"] for c in search(brief[1], brief[2], brief[3], k=10)])
