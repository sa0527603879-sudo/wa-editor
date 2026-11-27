from app import anim_bot
def test_parse_and_flag():
    assert anim_bot.parse("אנימציה: סרטון על עסק\nתסריט: העסק גדל. תתחיל.") == ("סרטון על עסק", "העסק גדל. תתחיל.")
    assert anim_bot.parse("תערוך לי את הסרטון") is None
    assert not anim_bot.enabled({}) and anim_bot.enabled({"ANIM_BOT_ENABLED": "1"})
def test_mismatch_withholds_video():
    path, msg = anim_bot.reply_for({"captions_verified_exact": False, "audio_vs_script": {"mismatches": [{"script": "הכסף", "heard": "הכיסף"}]}})
    assert path is None and "הכסף" in msg
def test_verified_returns_video_with_attribution():
    path, cap = anim_bot.reply_for({"captions_verified_exact": True, "out": "/x.mp4", "caption": anim_bot.ATTRIBUTION})
    assert path == "/x.mp4" and "CC BY 4.0" in cap
