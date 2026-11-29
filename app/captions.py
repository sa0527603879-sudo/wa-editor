"""ASS subtitle generation. ALL on-screen text goes through libass, never
ffmpeg drawtext: libass has proper bidi/shaping for Hebrew. Phrase-level
captions only (no per-word karaoke splits) — word-level splits with the wrong
style encoding reverse Hebrew word order (known libass/ffmpeg bug class).
Every style uses Encoding -1: libass then takes the paragraph base direction
from the text (RTL for Hebrew). With Encoding 1 the base is LTR, and any
override tag inside a line (emphasis colour, pop) made libass lay the runs out
left-to-right, scrambling Hebrew word order (verified with OCR, 2026-11-29)."""
import re
from pathlib import Path
from .edl import EditDecisionList

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: phrase,Noto Sans,58,&H00FFFFFF,&H000019FF,&H00000000,&H96000000,1,0,0,0,100,100,0,0,1,3.5,1,2,60,60,170,-1
Style: overlay-tr,Noto Sans,40,&H00FFFFFF,&H000019FF,&H78000000,&H96000000,1,0,0,0,100,100,0,0,3,14,0,9,60,60,60,-1
Style: overlay-tl,Noto Sans,40,&H00FFFFFF,&H000019FF,&H78000000,&H96000000,1,0,0,0,100,100,0,0,3,14,0,7,60,60,60,-1
Style: overlay-c,Noto Sans,64,&H00FFFFFF,&H000019FF,&H78000000,&H96000000,1,0,0,0,100,100,0,0,3,18,0,8,60,60,60,-1
Style: overlay-b,Noto Sans,40,&H00FFFFFF,&H000019FF,&H78000000,&H96000000,1,0,0,0,100,100,0,0,3,14,0,2,60,60,300,-1
Style: lower-third,Noto Sans,44,&H00FFFFFF,&H000019FF,&H78000000,&H96000000,1,0,0,0,100,100,0,0,3,16,0,1,60,60,430,-1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

KNOWN_STYLES = set(re.findall(r"^Style: ([\w-]+),", HEADER, re.M))
CAPTION_STYLE_DEFAULT = "phrase"

def caption_style(name: str) -> str:
    """A caption may only use a style the ASS header defines. An unknown name
    (a model invented "bold") would make libass fall back to a tiny default
    font at the bottom edge: never pass it through."""
    return name if name in KNOWN_STYLES and not name.startswith("overlay") and name != "lower-third" else CAPTION_STYLE_DEFAULT

def _ts(t: float) -> str:
    if t < 0:
        t = 0.0
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"

MAX_LINE = 34  # chars per caption line at phrase style on 1080w

def _wrap(text: str) -> str:
    """Split long captions into balanced ASS lines (\\N). Prevents frame-edge
    overflow and one-word orphan lines: for two lines pick the split that
    minimizes the longer line."""
    if len(text) <= MAX_LINE:
        return text
    words = text.split(" ")
    if len(text) <= 2 * MAX_LINE and len(words) >= 2:
        best = min(range(1, len(words)),
                   key=lambda i: max(len(" ".join(words[:i])), len(" ".join(words[i:]))))
        a, b = " ".join(words[:best]), " ".join(words[best:])
        if max(len(a), len(b)) <= MAX_LINE + 6:
            return a + "\\N" + b
    lines, cur = [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > MAX_LINE:
            lines.append(cur); cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return "\\N".join(lines)

HEB = re.compile(r"[\u0590-\u05FF]")
TRAIL_PUNCT = re.compile(r"([.,!?…:;\-]+)$")

def _clean(text: str) -> str:
    # ASS event text: braces and newlines must be neutralized
    t = text.replace("{", "(").replace("}", ")").replace("\n", " ").strip()
    # Hebrew sentence ending in ASCII punctuation: anchor the trailing marks as RTL
    # with an RLM, otherwise libass places them at the visual start (right edge).
    if HEB.search(t) and TRAIL_PUNCT.search(t):
        t += "\u200F"
    return t

OVERLAY_STYLE = {"top-right": "overlay-tr", "top-left": "overlay-tl", "center": "overlay-c", "bottom": "overlay-b", "lower-third": "lower-third"}

EMPHASIS_TAG = "{\\c&H0000D7FF&\\fscx118\\fscy118}"   # gold, slightly larger (BGR)
EMPHASIS_END = "{\\c&H00FFFFFF&\\fscx100\\fscy100}"
POP_TAG = "{\\fad(70,90)\\fscx82\\fscy82\\t(0,140,\\fscx100\\fscy100)}"


def _animate_caption(text: str, c) -> str:
    """Pop-in entrance and optional single-word emphasis, all via libass tags.
    Emphasis only applies to a word that is literally in the caption text
    (never invents text); the word is highlighted, not split off."""
    if c.emphasis:
        e = _clean(c.emphasis).rstrip("\u200f")
        if e and e in text:
            text = text.replace(e, EMPHASIS_TAG + e + EMPHASIS_END, 1)
    if c.animate == "pop":
        text = POP_TAG + text
    return text


def build_ass(edl: EditDecisionList, out_path: Path) -> Path:
    lines = [HEADER.format(w=edl.target_width, h=edl.target_height)]
    for c in sorted(edl.captions, key=lambda x: x.start):
        lines.append(f"Dialogue: 0,{_ts(c.start)},{_ts(c.end)},{caption_style(c.style)},,0,0,0,,{_animate_caption(_wrap(_clean(c.text)), c)}\n")
    for o in sorted(edl.overlays, key=lambda x: x.start):
        style = OVERLAY_STYLE[o.position]
        txt = _clean(o.text)
        if o.animate and o.position == "lower-third":
            # slide in from off-screen left over 350ms, then hold
            y = edl.target_height - 430  # above the 3-line caption zone (170 + ~3x70)
            txt = "{\\move(-700,%d,60,%d,0,350)\\fad(100,150)}" % (y, y) + txt
        elif o.animate:
            txt = "{\\fad(180,220)\\t(0,180,\\fscx112\\fscy112)\\t(180,320,\\fscx100\\fscy100)}" + txt
        lines.append(f"Dialogue: 1,{_ts(o.start)},{_ts(o.end)},{style},,0,0,0,,{txt}\n")
    used = set(re.findall(r"^Dialogue: \d+,[^,]*,[^,]*,([^,]+),", "".join(lines), re.M))
    if not used <= KNOWN_STYLES:
        raise RuntimeError(f"ASS uses undefined styles: {sorted(used - KNOWN_STYLES)}")
    out_path.write_text("".join(lines), encoding="utf-8")
    return out_path
