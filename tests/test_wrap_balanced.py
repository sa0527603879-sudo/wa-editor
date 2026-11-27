from app.captions import _wrap


def test_no_orphan_word():
    out = _wrap("ועכשיו אני אומר משפט שני, קצת יותר ארוך,")
    a, b = out.split("\\N")
    assert len(b.split()) >= 2


def test_short_unchanged():
    assert _wrap("שלום עולם") == "שלום עולם"


def test_all_lines_reasonable():
    for t in ["שלום, זהו מבחן של העורך האישי של שלומי.", "כדי לבדוק שהכתוביות בעברית עובדות כמו שצריך."]:
        for line in _wrap(t).split("\\N"):
            assert len(line) <= 40 and len(line.split()) >= 2
