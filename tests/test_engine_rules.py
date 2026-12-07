"""Iron rules of the modular engine (editor/engine), checked in code:
1 no synthesised music, 2 no speech denoising, 3 type never behind the subject, 6 SFX peak on the cut,
plus glyph coverage, logical (never reversed) Hebrew order, and duplicate-take removal."""
import json
import re
from pathlib import Path

import numpy as np
import pytest

from editor.engine import assets, layout, mix, retakes, talking_head, qa_studio

ROOT = Path(__file__).resolve().parents[1]
HAVE_ASSETS = (assets.root() / "FONTS_MASTER" / "fonts_catalog.json").exists()


def test_forbidden_filters_rejected():
    for bad in ("afftdn=nf=-25", "anlmdn", "arnndn=m=x", "sine=f=440", "aevalsrc=0", "anoisesrc"):
        with pytest.raises(ValueError):
            mix._check_chain(f"[0:a]{bad}[x]")
    mix._check_chain("[0:a]highpass=f=60,loudnorm=I=-14[x]")


def test_no_denoiser_anywhere_in_engine_code():
    for p in list((ROOT / "editor" / "engine").glob("*.py")) + list((ROOT / "editor" / "fx").glob("*.py")):
        src = p.read_text(encoding="utf-8")
        # a denoiser used as an ffmpeg filter looks like "afftdn=..." / "afftdn," / "afftdn[" (prose and the FORBIDDEN list don't)
        assert not re.search(r"(afftdn|anlmdn|arnndn|afwtdn)\s*[=,\[:]", src), p.name


def test_music_must_come_from_music_master(tmp_path):
    fake = tmp_path / "synth.wav"; fake.write_bytes(b"RIFF")
    with pytest.raises(ValueError):
        mix.mix(str(fake), [(0, 1)], str(tmp_path / "o.m4a"), 1.0, music={"path": str(fake), "start": 0, "gain_db": 0})


def test_loudness_targets():
    assert mix.TARGET_I == -14.0 and mix.TARGET_TP <= -1.2 and qa_studio.TP_MAX == -1.2


def test_sfx_peak_lands_on_cut():
    assert mix.peak_align(10.0, 180) == pytest.approx(9.82)
    assert mix.peak_align(0.05, 400) == 0.0
    tl = {"sound": {"music": {"path": str(Path("x") / "MUSIC_MASTER" / "a.mp3")}, "major_transitions": 9, "sfx_share": 0.33,
                    "sfx": [{"cut": 5.0, "peak_ms": 250, "at": 4.75}]}}
    assert qa_studio.sound(tl)["sfx_peak_on_cut"]
    tl["sound"]["sfx"][0]["at"] = 5.0
    assert not qa_studio.sound(tl)["sfx_peak_on_cut"]


def test_sfx_share_between_30_and_40_percent_rule():
    base = {"music": None, "major_transitions": 12, "sfx": []}
    assert not qa_studio.sound({"sound": {**base, "sfx_share": 0.1}})["sfx_share_ok"]
    assert qa_studio.sound({"sound": {**base, "sfx_share": 0.33}})["sfx_share_ok"]
    assert not qa_studio.sound({"sound": {**base, "sfx_share": 0.8}})["sfx_share_ok"]


def _disk_mask(h=160, w=90, cx=45, cy=60, r=28):
    yy, xx = np.mgrid[:h, :w]
    m = np.zeros((h, w), np.uint8); m[(yy - cy) ** 2 + (xx - cx) ** 2 < r * r] = 255
    m[cy:, cx - 35:cx + 35] = 255   # shoulders / body down to the frame edge
    return m


def test_free_rect_never_touches_subject():
    m = _disk_mask()
    for x, z in ((0.5, 1.2), (0.7, 1.35), (0.3, 1.35)):
        occ = layout.project(m, 1080, 1920, 720, 1280, 0.5, 0.375, x, 0.4, z)
        grown = layout.grow(occ, 34)
        r = layout.largest_free(grown, (56, 210, 1024, 1300))
        assert r is not None
        rx, ry, rw, rh = r
        cells = occ[ry // 10:(ry + rh) // 10, rx // 10:(rx + rw) // 10]
        assert cells.sum() == 0


def test_chunks_keep_spoken_order():
    words = [{"w": w, "s": i * 0.4, "e": i * 0.4 + 0.35} for i, w in
             enumerate("ובסוף, היא שתלה אפקטי סאונד מדויקים על כל מעבר כדי שלא תורידו את העיניים.".split())]
    ch = talking_head._chunks(words)
    assert [w["w"] for c in ch for w in c] == [w["w"] for w in words]
    assert all(1 < len(c) <= 6 for c in ch)


def test_logical_order_check_catches_reversal():
    words = [{"w": w} for w in "אף עורך וידאו לא נגע בזה".split()]
    ok = {"type": [{"text": "אף עורך וידאו", "lines": ["אף עורך", "וידאו"]}]}
    bad = {"type": [{"text": "וידאו עורך אף", "lines": ["וידאו עורך אף"]}]}
    assert qa_studio.logical_order(ok, words) == []
    assert qa_studio.logical_order(bad, words)


def test_retake_keeps_last_take():
    ws = []
    t = 0.0
    for phrase in (["ולאחר", "מכן,"], ["ולאחר", "מכן,"], ["ובסוף,"], ["היא", "שתלה", "אפקטים"]):
        for w in phrase:
            ws.append({"w": w, "s": t, "e": t + 0.3}); t += 0.35
        t += 1.0
    drops = retakes.find(ws, "he")
    dropped = {i for d in drops for i in d["words"]}
    assert dropped == {0, 1, 2, 3}
    assert 4 not in dropped and 5 not in dropped


@pytest.mark.skipif(not HAVE_ASSETS, reason="FONTS_MASTER not on this machine")
def test_every_catalog_font_covers_hebrew_digits_punct():
    probe = "אבגדהוזחטיכךלמםנןסעפףצץקרשת 0123456789 .,!?:-\"'()%"
    fonts = assets.fonts()["fonts"]
    assert len(fonts) > 50
    bad = [f["id"] for f in fonts if not assets.supports(f, probe)]
    assert not bad, bad[:10]


LATEST = sorted((ROOT / "data" / "meta_test").glob("out_th*/timeline.json"), key=lambda p: p.stat().st_mtime)


@pytest.mark.skipif(not LATEST, reason="no rendered test timeline")
def test_meta_test_timeline_rules():
    tl = json.loads(LATEST[-1].read_text(encoding="utf-8"))
    comps = [b["comp"] for b in tl["beats"]]
    fams = [t["family"] for t in tl["type"]]
    assert all(a != b for a, b in zip(comps, comps[1:])), "two neighbouring beats share a composition"
    assert all(a != b for a, b in zip(fams, fams[1:])), "two neighbouring beats share a font"
    assert len(set(t["size"] for t in tl["type"])) >= 4
    assert len({round(k["x"], 2) for k in tl["clips"][0]["keys"]}) >= 3, "the subject never moves"
    assert all(t["size"] >= talking_head.MIN_SIZE for t in tl["type"])
