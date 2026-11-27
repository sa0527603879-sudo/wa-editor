import pytest

@pytest.fixture(autouse=True)
def _isolate_main_globals(monkeypatch):
    """app.main keeps per-chat state in module globals (_last_project, _pending_video). Some tests drive
    code paths that write them (e.g. the queued-worker path records the last project), which leaked into
    later tests (test_telegram_webhook saw chat 42 as having a project). Give every test fresh dicts."""
    try:
        import app.main as m
    except Exception:
        yield; return
    monkeypatch.setattr(m, "_last_project", {})
    monkeypatch.setattr(m, "_pending_video", {})
    yield
