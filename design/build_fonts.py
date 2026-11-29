"""Builds design/fonts.json = verified facts (from installed @fontsource packages, see
fonts.verified.json) + art-direction curation below. Run: python3 design/build_fonts.py
Roles are 0-3 suitability scores. slop_risk: how easily the face reads as generic/auto-edit."""
import json
from pathlib import Path
HERE = Path(__file__).parent
V = json.loads((HERE / "fonts.verified.json").read_text())

OFL_TERMS = {"server_rendering": True, "commercial_video_output": True, "ai_driven_selection": True,
             "ai_training": "not needed; OFL has no field-of-use limit", "restriction": "do not sell the font files alone; keep the OFL notice if redistributing files"}

# id: (category, voice, captions, headlines, special, caption_weights, headline_weights, pair_with, slop_risk, notes)
C = {
 "heebo": ("sans-grotesk", ["neutral", "contemporary", "clean"], 3, 3, 0, [600, 700, 800], [800, 900], ["frank-ruhl-libre", "secular-one", "karantina", "inter"], "medium", "Israeli workhorse; neutral, so it needs strong hierarchy to avoid looking default."),
 "assistant": ("sans-humanist", ["warm", "readable", "calm"], 3, 2, 0, [600, 700, 800], [800], ["secular-one", "bellefair", "frank-ruhl-libre", "manrope"], "low", "Best long-caption legibility; humane rhythm."),
 "rubik": ("sans-rounded-geometric", ["friendly", "bold", "modern"], 3, 3, 1, [500, 700], [800, 900], ["suez-one", "gveret-levin", "inter"], "medium", "Very common in Israeli social video; use with a distinctive partner or restrained colour."),
 "ibm-plex-sans-hebrew": ("sans-technical", ["engineered", "precise", "corporate"], 2, 2, 0, [500, 600, 700], [700], ["jetbrains-mono", "frank-ruhl-libre"], "low", "Tech/business explainers; pairs with its own Latin."),
 "noto-sans-hebrew": ("sans-neutral", ["neutral", "utilitarian"], 2, 1, 0, [600, 700], [800], ["noto-serif-hebrew"], "high", "Fallback only; reads as system default."),
 "open-sans": ("sans-humanist", ["neutral", "web"], 2, 1, 0, [600, 700], [800], ["playfair-display"], "high", "Generic web look; avoid as a brand voice."),
 "alef": ("sans-humanist", ["bilingual", "modest", "literary"], 2, 1, 0, [700], [700], ["frank-ruhl-libre", "fraunces"], "low", "Only 2 weights; good for calm, text-heavy content."),
 "varela-round": ("sans-rounded", ["soft", "approachable"], 2, 1, 0, [400], [400], ["secular-one"], "medium", "Single weight; soft brands, kids, wellness."),
 "fredoka": ("sans-rounded", ["playful", "chunky", "warm"], 2, 3, 1, [500, 600], [600, 700], ["assistant"], "medium", "Playful headlines; never for serious topics."),
 "miriam-libre": ("sans-classic-israeli", ["classic", "local", "straightforward"], 2, 2, 0, [600, 700], [700], ["david-libre", "frank-ruhl-libre"], "low", "Revival of an Israeli classic; local, slightly retro."),
 "secular-one": ("sans-heavy", ["loud", "confident", "poster"], 2, 3, 0, [400], [400], ["assistant", "heebo", "bricolage-grotesque"], "low", "One heavy weight: great hooks and punch words; captions only for short bursts."),
 "lunasima": ("sans-humanist", ["light", "editorial"], 1, 1, 0, [700], [700], ["frank-ruhl-libre"], "low", "Two weights; secondary text."),
 "m-plus-1p": ("sans-geometric", ["geometric", "airy"], 1, 1, 0, [700], [800], ["inter"], "medium", "Hebrew is a secondary script here; check glyph quality before heavy use."),
 "m-plus-rounded-1c": ("sans-rounded", ["soft", "geometric"], 1, 1, 0, [700], [800], ["inter"], "medium", "Hebrew is a secondary script; check quality first."),
 "arimo": ("sans-neutral", ["default", "arial-metric"], 1, 0, 0, [700], [700], [], "high", "Arial-metric: reads as default. Fallback only."),
 "google-sans": ("sans-geometric", ["clean", "product", "tech"], 2, 2, 0, [500, 700], [700], ["frank-ruhl-libre"], "medium", "Product/tech feel; risk of looking like Google UI."),
 "frank-ruhl-libre": ("serif-book", ["authoritative", "literary", "classic"], 1, 3, 1, [500, 700], [700, 900], ["heebo", "assistant", "alef"], "low", "Premium headlines, quotes, documentary/editorial voice."),
 "david-libre": ("serif-classic", ["traditional", "formal"], 1, 2, 1, [500, 700], [700], ["miriam-libre"], "medium", "Formal, traditional; quotes and titles."),
 "noto-serif-hebrew": ("serif-neutral", ["neutral", "formal"], 1, 2, 0, [600, 700], [800], ["noto-sans-hebrew"], "medium", "Wide weight range; neutral serif."),
 "noto-rashi-hebrew": ("serif-rashi", ["scholarly", "judaica"], 0, 1, 3, [], [600], ["frank-ruhl-libre"], "low", "Special: Torah/Judaica commentary contexts only."),
 "bellefair": ("serif-display-contrast", ["elegant", "luxury", "fashion"], 0, 3, 1, [], [400], ["assistant", "heebo"], "low", "High contrast; large sizes only. Luxury, beauty, events."),
 "suez-one": ("serif-slab-heavy", ["sturdy", "retro", "punchy"], 1, 3, 0, [400], [400], ["rubik", "assistant"], "low", "Heavy slab headlines with character."),
 "tinos": ("serif-neutral", ["default", "times-metric"], 0, 1, 0, [], [700], [], "high", "Times-metric default look; avoid."),
 "cardo": ("serif-scholarly", ["scholarly", "old-world"], 0, 2, 1, [], [700], ["alef"], "low", "Historic/academic quotes."),
 "libertinus-serif": ("serif-book", ["bookish", "calm"], 0, 2, 0, [], [600, 700], ["assistant"], "low", "Book-like quotes."),
 "bona-nova": ("serif-oldstyle", ["classic", "warm", "european"], 0, 2, 1, [], [700], ["heebo"], "low", "Old-style; quotes and titles."),
 "karantina": ("display-condensed", ["urgent", "editorial", "poster"], 1, 3, 1, [700], [700], ["heebo", "assistant", "bebas-neue"], "low", "Tall condensed headlines; strong hooks in tight space."),
 "amatic-sc": ("display-handdrawn", ["handmade", "casual", "crafty"], 0, 2, 2, [], [700], ["assistant"], "high", "Overused 'handmade' cliché; only when the content is genuinely crafty."),
 "gveret-levin": ("display-handwriting", ["personal", "handwritten", "intimate"], 1, 2, 3, [400], [400], ["rubik", "heebo"], "medium", "Handwritten annotations, personal notes, callouts."),
 "playpen-sans-hebrew": ("display-handwriting-sans", ["casual", "friendly", "notes"], 2, 1, 2, [500, 600], [700], ["heebo"], "medium", "Casual captions for vlogs; avoid for authority."),
 "solitreo": ("display-cursive-ladino", ["heritage", "cursive"], 0, 1, 3, [], [400], ["frank-ruhl-libre"], "low", "Special heritage/cultural contexts."),
 "handjet": ("display-modular", ["digital", "retro-tech", "pixel"], 0, 2, 3, [], [500, 700], ["ibm-plex-sans-hebrew"], "medium", "Tech/gaming accents; one element at most."),
 "cousine": ("mono", ["code", "terminal"], 0, 1, 2, [], [700], ["ibm-plex-sans-hebrew"], "medium", "Data/code labels; timestamps."),
 "rubik-dirt": ("display-effect", ["grunge", "street"], 0, 1, 2, [], [400], ["heebo"], "high", "Effect face: high slop risk. Only for explicit street/grunge briefs."),
 "rubik-wet-paint": ("display-effect", ["horror", "drip"], 0, 1, 2, [], [400], ["heebo"], "high", "Effect face: novelty only."),
 "rubik-80s-fade": ("display-effect", ["retro", "80s"], 0, 1, 2, [], [400], ["heebo"], "high", "Effect face: explicit retro briefs only."),
 "inter": ("latin-sans-grotesk", ["neutral", "precise", "ui"], 3, 2, 0, [600, 700], [800], ["heebo", "frank-ruhl-libre"], "medium", "Latin partner for Hebrew grotesks; English captions."),
 "manrope": ("latin-sans-geometric", ["modern", "friendly"], 2, 2, 0, [600, 700], [800], ["assistant"], "low", "English captions with warmth."),
 "archivo": ("latin-sans-grotesk", ["sturdy", "editorial", "wide range"], 2, 3, 0, [600, 700], [800, 900], ["heebo", "karantina"], "low", "English headlines; has width axis in variable form."),
 "bricolage-grotesque": ("latin-sans-display", ["characterful", "contemporary"], 1, 3, 1, [600], [700, 800], ["secular-one", "assistant"], "low", "Distinctive English headlines."),
 "bebas-neue": ("latin-display-condensed", ["poster", "loud"], 0, 3, 0, [], [400], ["karantina", "heebo"], "high", "Overused in auto-edits; use sparingly."),
 "oswald": ("latin-display-condensed", ["sporty", "news"], 1, 2, 0, [500], [600], ["karantina"], "medium", "Condensed English labels."),
 "dm-serif-display": ("latin-serif-display", ["elegant", "editorial"], 0, 3, 0, [], [400], ["suez-one", "bellefair"], "low", "English editorial headlines."),
 "playfair-display": ("latin-serif-display", ["luxury", "fashion"], 0, 3, 0, [], [600, 800], ["bellefair", "assistant"], "medium", "Common 'luxury' choice; can look templated."),
 "fraunces": ("latin-serif-soft", ["warm", "quirky", "editorial"], 0, 3, 1, [], [600, 800], ["frank-ruhl-libre", "alef"], "low", "Characterful English serif; pairs with Frank Ruhl."),
 "jetbrains-mono": ("latin-mono", ["code", "technical"], 0, 1, 2, [], [700], ["ibm-plex-sans-hebrew"], "low", "Code/data labels."),
}
fonts = []
for fid, v in V.items():
    cat, voice, cap, head, spec, cw, hw, pair, slop, notes = C[fid]
    fonts.append(dict(id=fid, **v, category=cat, voice=voice, roles=dict(captions=cap, headlines=head, special=spec),
                      caption_weights=[w for w in cw if w in v["weights"]], headline_weights=[w for w in hw if w in v["weights"]],
                      pair_with=pair, slop_risk=slop, notes=notes, source="Google Fonts via npm " + v["npm"],
                      license_terms=OFL_TERMS if v["license"] == "OFL-1.1" else None))
assert all(set(f["pair_with"]) <= set(V) for f in fonts), "pairing references unknown font"
(HERE / "fonts.json").write_text(json.dumps({"version": 1, "fonts": fonts,
    "excluded": [{"source": "AlefAlefAlef / Fontimonim free-licence fonts", "reason": "own free licence does not grant server use; EULA AI clause (02.10.2026) needs written consent"},
                 {"source": "Paid Israeli foundries (AAA, Fontbit, Fontype, Masterfont, Hagilda, Hafontia BN...)", "reason": "require purchase + app/broadcast licence; owner approval needed"},
                 {"source": "Rubik effect faces beyond 3 samples", "reason": "high slop risk; add only on explicit brief"}]}, ensure_ascii=False, indent=1))
print(len(fonts), "fonts;", sum(f["hebrew"] for f in fonts), "with Hebrew")
