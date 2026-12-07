"""Stage 2: tightening (dead air, fillers), jump-cut framing, caption breaks, quality gates."""
import subprocess, numpy as np, soundfile as sf
import pytest
from editor.reel import tighten, qa
from editor.reel.build import _pieces, caption_groups

PACE = dict(max_gap=0.4, keep_gap=0.2, fillers=True, cut_zoom=1.1)

def W(*spec):
    return [dict(w=w, s=s, e=e, p=0.9) for w, s, e in spec]

def test_asr_gaps_only_long_pauses_are_cut():
    words = W(("שלום", 0.0, 0.5), ("לכולם", 0.6, 1.0), ("היום", 2.5, 2.9), ("נדבר", 3.0, 3.4))
    c = tighten.plan(words, 0.0, 3.4, "he", PACE)
    assert c.cuts == 1                                    # the 0.1 s gaps stay, the 1.5 s pause goes
    assert c.out_s == pytest.approx(3.4 + 0.25 - 1.5 + 0.2, abs=0.05)    # source starts at 0: no lead-in to add
    for a, b in c.segments:                               # frame grid
        assert abs(a * 30 - round(a * 30)) < 1e-6 and abs(b * 30 - round(b * 30)) < 1e-6
    wo = c.words_out(words)
    assert [w["w"] for w in wo] == ["שלום", "לכולם", "היום", "נדבר"]
    assert all(b["s"] >= a["s"] for a, b in zip(wo, wo[1:])) and wo[-1]["e"] <= c.out_s + 1e-6
    assert wo[2]["s"] - wo[1]["e"] == pytest.approx(0.2, abs=0.04)   # the pause left is keep_gap

def test_fillers_removed_and_mapping_roundtrip():
    words = W(("אז", 0.0, 0.3), ("אממ", 0.4, 0.9), ("בואו", 1.0, 1.3), ("נתחיל", 1.35, 1.8))
    c = tighten.plan(words, 0.0, 1.8, "he", PACE)
    assert c.dropped_fillers == 1 and "אממ" not in [w["w"] for w in c.words_out(words)]
    for u in np.linspace(0, c.out_s - 0.01, 20):
        assert c.to_out(c.to_src(u)) == pytest.approx(u, abs=1e-6)

def test_whole_keeps_the_clock():
    words = W(("a", 1.0, 1.2), ("b", 3.0, 3.2))
    c = tighten.whole(words, 1.0, 3.2)
    assert c.segments == [(1.0, round(3.2 * 30) / 30)] and c.words_out(words)[1]["s"] == pytest.approx(2.0)

def test_silences_found_in_real_audio(tmp_path):
    sr = 16000; t = np.arange(sr) / sr
    tone = 0.3 * np.sin(2 * np.pi * 220 * t); quiet = 0.0005 * np.random.default_rng(1).standard_normal(sr)
    y = np.concatenate([tone, quiet, tone[: sr // 2]]).astype(np.float32)   # 1 s talk, 1 s silence, 0.5 s talk
    wav = tmp_path / "a.wav"; sf.write(wav, y, sr)
    sil = tighten._silences(str(wav), 0.0, 2.5)
    longest = max(sil, key=lambda x: x[1] - x[0])
    assert longest[0] == pytest.approx(1.0, abs=0.05) and longest[1] == pytest.approx(2.0, abs=0.05)
    # ASR says the first word lasts until 1.8 s (smeared into the silence): the audio still wins
    words = W(("one", 0.0, 1.8), ("two", 2.0, 2.5))
    c = tighten.plan(words, 0.0, 2.5, "en", PACE, src_path=str(wav))
    assert c.cuts == 1 and c.out_s < 2.0

def test_pieces_continue_camera_and_alternate_framing():
    cut = tighten.Cut(segments=[(0.0, 2.0), (3.0, 5.0), (6.0, 8.0)], kept=[], source_s=8, out_s=6)
    tpl = dict(src="v.mp4", sw=1920, sh=1080, layout="track", reframe=dict(mode="track", keys=[dict(t=0, zoom=1.0), dict(t=8, zoom=1.08)]),
               punch=[dict(t=3.5, d=1.1, amount=1.1)])
    ps, _ = _pieces(tpl, 0.0, 8.0, cut, 30, 1.1, False)
    assert [p["at"] for p in ps] == [0.0, 2.0, 4.0]
    assert [p.get("zoom_mul", 1) for p in ps] == [1, 1.1, 1]          # every jump cut flips the framing
    assert ps[1]["reframe"]["keys"][0]["t"] == -3.0                    # the slow push continues across cuts
    assert ps[1]["punch"][0]["t"] == pytest.approx(0.5) and "punch" not in ps[0]
    assert "fade_in" not in ps[0] and ps[0]["fade_out"] == 2 and ps[1]["fade_in"] == 2 and "fade_out" not in ps[2]

def test_caption_never_ends_on_a_leaning_word():
    words = W(("הסיפור", 0, .3), ("הזה", .3, .6), ("של", .6, .8), ("המלחמה", .8, 1.2), ("נגמר", 1.2, 1.5))
    gs = caption_groups(words, 3, 0.0, lang="he")
    assert gs[0]["words"][-1]["w"] != "של" and gs[1]["words"][0]["w"] == "של"

def test_qa_timeline_catches_holes_and_overlaps():
    tl = dict(duration=4.0, lang="he", captions=[dict(s=0, e=2.1, words=[dict(w="א")]), dict(s=2.0, e=3, words=[dict(w="ב")])],
              clips=[dict(at=0, **{"in": 0}, out=1.5), dict(at=1.8, **{"in": 3}, out=4)])
    rules = {i["rule"] for i in qa.timeline(tl)}
    assert {"caption-overlap", "pieces-gap"} <= rules

def test_qa_click_detector():
    sr = 48000; t = np.arange(sr) / sr; y = (0.1 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)
    assert qa.clicks(y, [0.5]) == []
    y2 = y.copy(); y2[sr // 2:] += 0.5                                 # a hard DC step = an audible click
    assert qa.clicks(y2, [0.5]) == [0.5]

def test_qa_he_text():
    assert qa.he([]) == "בדיקת איכות: עבר ✓"
    assert "שתיקה ארוכה" in qa.he([dict(rule="dead-air", severity="warn", where=3.2)])

def _fake_kit(role_files):
    return dict(library="x", roles={r: [dict(title=f"{r}{i}", file=f"{r}{i}.wav", peak_s=0.2, active_db=-20.0, dur=1.0, phone_band=0.5)
                                        for i in range(n)] for r, n in role_files.items()})

def test_sfx_follow_the_owner_rules(monkeypatch):
    from editor.sound import sfx
    monkeypatch.setattr(sfx, "kit", lambda refresh=False: _fake_kit(dict(whoosh=3, hit=3, swell=2)))
    T = dict(intensity=3)
    clips = [dict(at=0.0, layout="track", punch=[dict(t=2.0), dict(t=2.5), dict(t=6.0)]), dict(at=8.0, layout="stacked"),
             dict(at=12.0, layout="stacked", punch=[dict(t=1.0)])]
    tl = dict(duration=20.0, fps=30, tokens=T, clips=clips, titles=[dict(s=0.0, e=3.0)], fx=[],
              captions=[dict(s=0, e=20, words=[dict(w="x", s=1.9, e=2.4)])])
    ev = sfx.plan(tl, voice_db=-18.0, seed="a")
    times = [e["t"] + 0.2 for e in ev]                                  # peak time
    assert len(ev) <= round(3 * 2.2) and all(b - a >= 1.2 - 1e-6 for a, b in zip(times, times[1:]))
    assert all(a["file"] != b["file"] for a, b in zip(ev, ev[1:]))      # never the same sound twice in a row
    assert {e["kind"] for e in ev} >= {"title", "layout", "punch"}
    lay = next(e for e in ev if e["kind"] == "layout")
    assert lay["t"] + 0.2 == pytest.approx(8.0 + 1 / 30, abs=1e-3)       # the peak lands one frame after the cut
    punch_on_word = next(e for e in ev if e["kind"] == "punch")
    assert punch_on_word["over_word"] and punch_on_word["gain_db"] == pytest.approx(-18 - 8 + 20)
    # a calm language: only the title gets a sound, nothing on punches or layout
    tl["tokens"] = dict(intensity=0)
    assert [e["kind"] for e in sfx.plan(tl, -18.0)] == ["title"]

def test_sfx_without_library_is_silent(monkeypatch):
    from editor.sound import sfx
    monkeypatch.setattr(sfx, "kit", lambda refresh=False: dict(library=None, roles={}))
    assert sfx.plan(dict(duration=10, tokens={}, titles=[dict(s=0, e=2)]), -18.0) == []

def test_presence_splits_a_missed_dissolve():
    from editor.reel.build import _shot_ranges
    smp = [dict(t=k / 2, faces=[], people=([dict(x=.7, y=.2, w=.2, h=.5)] if k / 2 >= 12 else [])) for k in range(60)]
    idx = dict(shots=[dict(s=0, e=30)], vision=dict(fps=2, samples=smp))
    rs = _shot_ranges(idx, 2.0, 28.0)
    assert len(rs) == 2 and rs[0][1] == pytest.approx(11.75, abs=0.3)   # slide part, then the speaker

def test_qa_hole_at_start():
    tl = dict(duration=3.0, lang="en", captions=[], clips=[dict(at=0.13, **{"in": 1}, out=3.87)])
    assert any(i["rule"] == "pieces-gap" and i["where"] == 0.0 for i in qa.timeline(tl))
