"""Resolve a design language (principles + ranges) into concrete design tokens for one video.
Tokens are the only place styles come from; render primitives never hard-code looks."""
import colorsys, json, random
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[2] / "design"
SAFE = {"reels": dict(top=250, bottom=420, side=70)}  # platform UI keeps these areas busy (1080x1920)
# Accent candidates: saturated but not neon, readable on dark footage. Picked by hue distance, not at random.
ACCENTS = ["#F2C14E", "#F28C38", "#E86F68", "#7BC8A4", "#5DB7DE", "#C9A7EB", "#F4E285", "#9AD1D4"]

def language(lang_id: str) -> dict:
    return json.loads((DESIGN / "languages" / f"{lang_id}.json").read_text())

def fonts() -> dict:
    return {f["id"]: f for f in json.loads((DESIGN / "fonts.json").read_text())["fonts"]}

def _hue(hex_: str) -> float:
    r, g, b = (int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hsv(r, g, b)[0] * 360

def pick_accent(footage_hue: float | None, accents: list[str] | None = None) -> str:
    """Complement of the footage's dominant hue, snapped to a curated accent set."""
    accents = accents or ACCENTS
    if footage_hue is None:
        return accents[0]
    target = (footage_hue + 180) % 360
    return min(accents, key=lambda c: min(abs(_hue(c) - target), 360 - abs(_hue(c) - target)))

def resolve(lang_id: str, width: int = 1080, height: int = 1920, footage_hue: float | None = None,
            platform: str = "reels", seed: int = 0) -> dict:
    L, F, rnd = language(lang_id), fonts(), random.Random(seed)
    def typeset(role):
        spec = L["type"][role]
        fid = next(f for f in spec["font"] if f in F)
        fam = F[fid]; ws = [w for w in fam["weights"] if spec["weight"][0] <= w <= spec["weight"][-1]] or fam["weights"][-1:]
        lat = spec.get("latin")
        return dict(font_id=fid, family=fam["family"], latin_family=F[lat]["family"] if lat in F else None,
                    weight=ws[-1], size=round(width * (spec["size_rel"][0] + spec["size_rel"][-1]) / 2),
                    line_height=spec.get("line_height", 1.15), max_words_per_line=spec.get("max_words_per_line", 4),
                    max_lines=spec.get("max_lines", 2), tracking=spec.get("tracking", 0), uppercase=spec.get("uppercase", False))
    m = L["motion"]; safe = SAFE[platform]
    cap_pos = L["caption"]["position"]
    caption_y = {"lower-third": height - safe["bottom"] - 140, "letterbox": height - safe["bottom"] - 70}.get(cap_pos, round(height * 0.6))
    aset = L["color"].get("accent_set")  # a language may restrict accents to its own palette
    accent = (pick_accent(footage_hue, aset) if aset else pick_accent(footage_hue))
    look = dict(L.get("look") or {}); title = dict(L.get("title") or {})
    if title.get("style") in ("card", "whisper"):
        title.setdefault("y", round(height * (0.34 if title["style"] == "card" else 0.2)))
    return dict(language=lang_id, intensity=L.get("intensity", 1), width=width, height=height, safe=safe,
                type={r: typeset(r) for r in L["type"]},
                color=dict(text=L["color"]["text"], accent=accent, accent_policy=L["color"]["accent_policy"],
                           scrim=L["color"]["scrim"]),
                caption=dict(**L["caption"], y=caption_y),
                motion=dict(enter_ms=round(sum(m["enter_ms"]) / 2), exit_ms=round(sum(m["exit_ms"]) / 2), easing=m["easing"],
                            rise_px=m.get("rise_px", 0), scale_from=m.get("scale_from", 1.0), zoom=m.get("zoom", {"allowed": False})),
                look=look or None, title=title, fx=L.get("fx") or {}, layout=L.get("layout") or {}, ui=L.get("ui") or {},
                transitions=L["transitions"], edit=L.get("edit") or {}, sound=L.get("sound") or {})
