"""Which route the test bot takes for a file, and the Hebrew QA line under a studio reel."""
from editor.bot import studio_route as sr

VIDEO_SHORT = {"duration": 76.0, "audio_only": False}
VIDEO_LONG = {"duration": 1800.0, "audio_only": False}
AUDIO = {"duration": 60.0, "audio_only": True}


def test_short_video_goes_to_studio_and_speech_decides():
    assert sr.route("", VIDEO_SHORT) == "decide"


def test_long_video_and_audio_stay_podcast():
    assert sr.route("", VIDEO_LONG) == "podcast"
    assert sr.route("תעשה אופנה", AUDIO) == "podcast"


def test_request_words_force_a_route():
    assert sr.route("קליפ אופנה, בלי טקסט", VIDEO_LONG) == "fashion"
    assert sr.route("תוציא 3 רילסים מתוך הפודקאסט", VIDEO_SHORT) == "podcast"
    assert sr.route("סטודיו, אני מדבר למצלמה", VIDEO_LONG) == "talking"


def test_speech_density():
    idx = {"asr": {"words": [{"w": "x"}] * 120}, "probe": {"duration": 60.0}}
    assert sr.speech_wpm(idx) == 120
    idx["asr"]["words"] = [{"w": "x"}] * 10
    assert sr.speech_wpm(idx) < sr.SPEECH_WPM


def test_qa_line_in_hebrew():
    res = {"pass": True, "qa_iterations": [{"pre": {"pass": True, "geometry": {"overlap_cells_max": 0}}}],
           "post": {"loudness": {"I": -14.0, "TP": -4.4}, "loudness_ok": True, "halo": {"over": True}}}
    txt = sr.qa_he(res, "talking")
    assert "עבר" in txt and "-14.0 LUFS" in txt and "הטקסט לא נוגע בגוף" in txt and "הילה" in txt
    res["pass"] = False; res["post"]["loudness_ok"] = False
    assert "לא עבר" in sr.qa_he(res, "talking") and "עוצמה" in sr.qa_he(res, "talking")


def test_fashion_caption_mentions_rejected_shots():
    tl = {"duration": 14.9, "clips": [{"ramp": True}, {}], "rejected_dark": ["city.mp4"],
          "sound": {"music": {"title": "Cat Walk", "bpm": 129.2}, "sfx": [1, 2]}}
    res = {"pass": True, "qa_iterations": [{"pre": {"pass": True, "text_ok": True, "cuts_off_beat": []}}], "post": {"loudness": {"I": -13.8, "TP": -1.6}}}
    cap = sr.caption("fashion", tl, res)
    assert "2 שוטים" in cap and "speed ramp" in cap and "פסלתי 1" in cap and "Cat Walk" in cap and "כל חיתוך על ביט" in cap
