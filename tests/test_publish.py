"""Publishing assistant (editor/publish): Buffer client requests and the Telegram flow, with no network and no keys."""
import json, os, time
from pathlib import Path

from editor.publish import buffer as bmod, flow

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "sample.mp4"

class Resp:
    def __init__(self, status, data):
        self.status_code = status; self._d = data; self.text = json.dumps(data)
    def json(self):
        return self._d
    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

class FakeBufferHTTP:
    """Answers the GraphQL queries the client sends, by operation keyword, and records everything."""
    def __init__(self, channels=None, post_status="sent", refuse_service=None):
        self.calls = []; self.posts = {}
        self.channels = channels if channels is not None else [
            {"id": "c_ig", "name": "ig", "displayName": "rentgen", "service": "instagram", "isQueuePaused": False},
            {"id": "c_yt", "name": "yt", "displayName": "SOL G", "service": "youtube", "isQueuePaused": False},
            {"id": "c_tt", "name": "tt", "displayName": "solg", "service": "tiktok", "isQueuePaused": False},
            {"id": "c_x", "name": "x", "displayName": "x", "service": "twitter", "isQueuePaused": False}]
        self.post_status = post_status; self.refuse_service = refuse_service
    def post(self, url, json=None, content=None, headers=None, timeout=None):
        self.calls.append(dict(url=url, json=json, headers=headers or {}, size=len(content or b"")))
        if url.endswith("/uploads"):
            return Resp(201, {"id": "asset1", "type": "video", "status": "processing"})
        q = json["query"]; v = json.get("variables") or {}
        if "account" in q:
            return Resp(200, {"data": {"account": {"organizations": [{"id": "org1", "name": "My organization"}]}}})
        if "channels(" in q:
            return Resp(200, {"data": {"channels": self.channels}})
        if "assets(" in q:
            return Resp(200, {"data": {"assets": {"edges": [{"node": {"id": "asset1", "status": "ready"}}]}}})
        if "createPost" in q:
            inp = v["in"]; svc = next(iter(inp["metadata"]), "")
            if svc == self.refuse_service:
                return Resp(200, {"data": {"createPost": {"message": "video too long for this network"}}})
            pid = f"p_{svc}"; self.posts[pid] = inp
            return Resp(200, {"data": {"createPost": {"post": {"id": pid, "status": "sending"}}}})
        if "post(input" in q:
            return Resp(200, {"data": {"post": {"id": v["id"], "status": self.post_status,
                                                 "externalLink": f"https://example.com/{v['id']}", "error": None}}})
        return Resp(200, {"errors": [{"message": "unknown query"}]})

class FakeTG:
    def __init__(self):
        self.sent = []; self.answers = []; self.n = 100
    def send(self, chat, text, reply_markup=None):
        self.n += 1; self.sent.append(dict(chat=chat, text=text, kb=reply_markup, id=self.n)); return {"message_id": self.n}
    def call(self, method, **p):
        self.answers.append((method, p)); return {}

def _client(fake):
    b = bmod.Buffer(key="test-key"); b.c = fake; return b

def test_channels_keeps_only_the_three_networks():
    chans = _client(FakeBufferHTTP()).channels()
    assert [c["service"] for c in chans] == ["instagram", "youtube", "tiktok"]

def test_upload_sends_tus_headers_and_waits_until_ready(tmp_path):
    fake = FakeBufferHTTP(); b = _client(fake)
    f = tmp_path / "clip.mp4"; f.write_bytes(b"x" * 1000)
    old = time.sleep; time.sleep = lambda s: None
    try:
        assert b.upload(f, poll_s=0) == "asset1"
    finally:
        time.sleep = old
    up = next(c for c in fake.calls if c["url"].endswith("/uploads"))
    assert up["headers"]["Upload-Length"] == "1000" and up["headers"]["Tus-Resumable"] == "1.0.0"
    assert "filename " in up["headers"]["Upload-Metadata"] and "organizationId " in up["headers"]["Upload-Metadata"]
    assert up["size"] == 1000

def test_metadata_meets_buffer_requirements():
    yt = bmod.metadata_for("youtube", "כותרת", True)["youtube"]
    assert yt["type"] == "short" and yt["title"] == "כותרת" and yt["categoryId"]
    assert bmod.metadata_for("youtube", "x", False)["youtube"]["type"] == "regularVideo"
    ig = bmod.metadata_for("instagram", "x", True)["instagram"]
    assert ig == {"type": "reel", "shouldShareToFeed": True}

def test_edit_words_keep_the_old_editor():
    assert flow.wants_edit("תערוך לי את זה לריל") and flow.wants_edit("פודקאסט")
    assert not flow.wants_edit("סרטון חדש על AI, קישור בביו")

def test_fallback_title_strips_hashtags_and_cuts():
    assert flow.fallback_title("שורה ראשונה #ai #בינה\nשורה שנייה") == "שורה ראשונה"
    assert len(flow.fallback_title("מילה " * 60)) <= 95
    assert flow.fallback_title("") == "סרטון חדש"

def test_full_flow_preview_toggle_and_publish(tmp_path):
    fake = FakeBufferHTTP(); tg = FakeTG()
    flow.POLL_EVERY_S = 0.01; bmod.UPLOAD_POLL_S = 0
    orig_init = bmod.Buffer.__init__
    def init(self, key=None, transport=None):
        orig_init(self, key="test-key"); self.c = fake
    bmod.Buffer.__init__ = init
    os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        job_dir = tmp_path / "20261213-120000"; job_dir.mkdir()
        src = job_dir / "source.mp4"; src.write_bytes(SAMPLE.read_bytes() if SAMPLE.exists() else b"x" * 10)
        flow.start(tg, 42, job_dir, src, "הסרטון החדש שלי #ai")
        job = job_dir.name
        assert job in flow.PENDING and "מוכן לפרסום" in tg.sent[-1]["text"]
        kb = tg.sent[-1]["kb"]["inline_keyboard"]
        assert len(kb[0]) == 3 and kb[1][0]["callback_data"] == f"u|{job}|go"
        cq = {"id": "q1", "message": {"chat": {"id": 42}, "message_id": tg.sent[-1]["id"]}}
        flow.on_callback(tg, cq, job, "t2")                       # untick TikTok
        assert "c_tt" not in flow.PENDING[job]["selected"]
        flow.on_text(tg, {"chat": {"id": 42}, "text": "כותרת: כותרת שלי"})
        assert flow.PENDING[job]["title"] == "כותרת שלי"
        flow.on_callback(tg, cq, job, "go")
        for _ in range(100):                                       # publish runs in a thread
            if job not in flow.PENDING: break
            time.sleep(0.05)
        flow_posts = fake.posts
        assert set(flow_posts) == {"p_instagram", "p_youtube"}     # TikTok was unticked
        assert flow_posts["p_youtube"]["metadata"]["youtube"]["title"] == "כותרת שלי"
        assert flow_posts["p_instagram"]["text"] == "הסרטון החדש שלי #ai"   # caption posted as written
        assert all(p["mode"] == "shareNow" and p["assets"] == [{"video": {"id": "asset1"}}] for p in flow_posts.values())
        assert "עלה" in tg.sent[-1]["text"]
        assert json.loads((job_dir / "publish.json").read_text(encoding="utf-8"))["posts"]
    finally:
        bmod.Buffer.__init__ = orig_init; flow.PENDING.clear(); flow.AWAIT_CAPTION.clear()

def test_video_without_caption_asks_first(tmp_path):
    fake = FakeBufferHTTP(); tg = FakeTG()
    orig_init = bmod.Buffer.__init__
    def init(self, key=None, transport=None):
        orig_init(self, key="test-key"); self.c = fake
    bmod.Buffer.__init__ = init
    try:
        job_dir = tmp_path / "20261213-130000"; job_dir.mkdir(); src = job_dir / "source.mp4"; src.write_bytes(b"x")
        flow.start(tg, 7, job_dir, src, "")
        assert "מה הכיתוב" in tg.sent[-1]["text"] and flow.AWAIT_CAPTION[7] == job_dir.name
        assert flow.on_text(tg, {"chat": {"id": 7}, "text": "כיתוב מאוחר"})
        assert flow.PENDING[job_dir.name]["caption"] == "כיתוב מאוחר" and "מוכן לפרסום" in tg.sent[-1]["text"]
    finally:
        bmod.Buffer.__init__ = orig_init; flow.PENDING.clear(); flow.AWAIT_CAPTION.clear()

def test_no_channels_connected_says_so(tmp_path):
    fake = FakeBufferHTTP(channels=[]); tg = FakeTG()
    orig_init = bmod.Buffer.__init__
    def init(self, key=None, transport=None):
        orig_init(self, key="test-key"); self.c = fake
    bmod.Buffer.__init__ = init
    try:
        job_dir = tmp_path / "j"; job_dir.mkdir(); src = job_dir / "s.mp4"; src.write_bytes(b"x")
        flow.start(tg, 1, job_dir, src, "שלום")
        assert "אין עדיין רשתות מחוברות" in tg.sent[-1]["text"] and not flow.PENDING
    finally:
        bmod.Buffer.__init__ = orig_init
