"""v2: design tokens, anti-slop validator, caption grouping, hook titles, sentence split."""
from editor.artdirect.tokens import resolve, pick_accent
from editor.artdirect import slop
from editor.reel.build import caption_groups, hook_title
from editor.podcast.moments_heuristic import sentences

LANGS = ["editorial-clean", "bold-social", "documentary-serif", "tech-precise"]

def test_every_language_resolves_to_installed_fonts():
    import json
    fonts = {f["id"]: f for f in json.load(open("design/fonts.json"))["fonts"]}
    for l in LANGS:
        T = resolve(l)
        for role, ty in T["type"].items():
            assert ty["font_id"] in fonts and ty["weight"] in fonts[ty["font_id"]]["weights"], (l, role)
        assert T["safe"]["top"] < T["caption"]["y"] < T["height"] - T["safe"]["bottom"]

def test_accent_is_complementary_and_curated():
    assert pick_accent(30).startswith("#") and pick_accent(None) == "#F2C14E"
    assert pick_accent(30) != pick_accent(210)

def _tl(lang="bold-social", **kw):
    T = resolve(lang)
    return dict(duration=30, tokens=T, captions=kw.get("captions", []), clips=kw.get("clips", []), titles=kw.get("titles", []), transitions=kw.get("transitions", []))

def test_slop_flags_zoom_overuse_and_long_titles():
    clips = [dict(punch=[dict(t=i, d=1, amount=1.1) for i in range(12)])]
    v = {x["rule"] for x in slop.check(_tl(clips=clips, titles=[dict(s=0, text="one two three four five six seven eight nine ten")]))}
    assert {"zoom-overuse", "title-too-long"} <= v
    assert "zoom-not-in-language" in {x["rule"] for x in slop.check(_tl("documentary-serif", clips=[dict(punch=[dict(t=1, d=1, amount=1.1)])]))}
    assert slop.check(_tl()) == []

def test_caption_groups_break_on_punctuation_and_pauses():
    W = [dict(w=w, s=i * 0.35, e=i * 0.35 + 0.3) for i, w in enumerate("one two three, four five six seven".split())]
    W[5]["s"] += 1.0; W[5]["e"] += 1.0; W[6]["s"] += 1.0; W[6]["e"] += 1.0
    g = caption_groups(W, 6, 0.0)
    assert [len(x["words"]) for x in g] == [3, 2, 2]
    assert all(a["e"] <= b["s"] + 1e-9 or b["s"] - a["e"] >= 0.25 for a, b in zip(g, g[1:]))

def test_hook_title_is_verbatim_and_short():
    t = hook_title("We lost contact with the satellite in 2011, and nobody knew why it happened")
    assert t.startswith("We lost contact") and len(t.split()) <= 9

def test_sentences_split_on_punctuation_and_gaps():
    W = [dict(w="Hello", s=0, e=0.3), dict(w="world.", s=0.35, e=0.7), dict(w="Next", s=2.0, e=2.2), dict(w="one", s=2.25, e=2.5)]
    S = sentences({"asr": {"words": W}})
    assert [s["text"] for s in S] == ["Hello world.", "Next one"]

def test_flash_groups_are_merged_into_neighbours():
    W = [dict(w=w, s=i * 0.2, e=i * 0.2 + 0.15) for i, w in enumerate("a b, c d".split())]
    g = caption_groups(W, 6, 0.0)
    assert len(g) == 1 and len(g[0]["words"]) == 4
