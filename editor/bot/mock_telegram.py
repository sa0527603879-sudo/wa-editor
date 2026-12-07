"""Minimal Telegram Bot API mock for end-to-end tests of the test bot (no network, no token).
Usage: python -m editor.bot.mock_telegram <port> <media_file> "<caption>" <out_dir>
Serves one audio message from the owner, then records everything the bot sends into out_dir.
Learning loop: with MOCK_FEEDBACK="<rating>|<comment>" (e.g. "4|the captions are too small"), after every video the
mock owner taps that rating button and then sends the comment as a plain message."""
import json, os, sys, time, shutil, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from email.parser import BytesParser
from email.policy import HTTP

PORT, MEDIA, CAPTION, OUT = int(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
OUT.mkdir(parents=True, exist_ok=True); LOG = OUT / "sent.jsonl"
OWNER = 8589910216
FEEDBACK = os.environ.get("MOCK_FEEDBACK", "")
KIND = os.environ.get("MOCK_KIND", "audio")   # "video" sends the file as a Telegram video (with its duration)
_media = {"file_id": "F1", "file_name": MEDIA.name, "file_size": MEDIA.stat().st_size}
if KIND == "video":
    import subprocess
    _media["duration"] = int(float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(MEDIA)],
                                                 capture_output=True, text=True).stdout.strip() or 0))
queue_ = [{"message_id": 1, "from": {"id": OWNER}, "chat": {"id": OWNER}, "caption": CAPTION, KIND: _media}]
state = {"update_id": 0, "message_id": 100}; lock = threading.Lock()

PLAN = os.environ.get("MOCK_PLAN", "ok")   # "ok", or "edit|<change request>" (asks for one change, then approves)
plan_state = {"edited": False}

def enqueue_plan(params: dict, message_id: int):
    """Simulate the owner answering a plan message (inline buttons with callback_data 'p|<job>|ok/edit')."""
    if "reply_markup" not in params or '"p|' not in params["reply_markup"]:
        return
    buttons = json.loads(params["reply_markup"])["inline_keyboard"][0]
    want_edit = PLAN.startswith("edit|") and not plan_state["edited"]
    data = next(b["callback_data"] for b in buttons if b["callback_data"].endswith("|edit" if want_edit else "|ok"))
    queue_.append({"_callback": {"id": f"pq{message_id}", "from": {"id": OWNER}, "data": data,
                                 "message": {"message_id": message_id, "chat": {"id": OWNER}}}})
    if want_edit:
        plan_state["edited"] = True
        queue_.append({"message_id": message_id + 2000, "from": {"id": OWNER}, "chat": {"id": OWNER}, "text": PLAN.split("|", 1)[1]})

def enqueue_feedback(params: dict, message_id: int):
    """Simulate the owner: tap the rating button under the video just sent, then type a comment."""
    if not FEEDBACK or "reply_markup" not in params:
        return
    rating, _, comment = FEEDBACK.partition("|")
    buttons = json.loads(params["reply_markup"])["inline_keyboard"][0]
    data = next(b["callback_data"] for b in buttons if b["text"].lstrip("✓") == rating)
    queue_.append({"_callback": {"id": f"cq{message_id}", "from": {"id": OWNER}, "data": data,
                                 "message": {"message_id": message_id, "chat": {"id": OWNER}}}})
    if comment:
        queue_.append({"message_id": message_id + 1000, "from": {"id": OWNER}, "chat": {"id": OWNER}, "text": comment})

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, obj, code=200):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if "/file/" in self.path:
            b = MEDIA.read_bytes(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        else:
            self.reply({"ok": False}, 404)
    def do_POST(self):
        method = self.path.rsplit("/", 1)[-1]
        ctype = self.headers.get("Content-Type", "")
        if ctype.startswith("multipart/form-data"):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body)
            params = {}
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition"); data = part.get_payload(decode=True)
                if name == "video":
                    n = len(list(OUT.glob("video*.mp4"))) + 1; (OUT / f"video{n}.mp4").write_bytes(data); params["video"] = f"video{n}.mp4"
                elif name == "photo":
                    n = len(list(OUT.glob("photo*.png"))) + 1; (OUT / f"photo{n}.png").write_bytes(data); params["photo"] = f"photo{n}.png"
                else:
                    params[name] = data.decode()
        else:
            n = int(self.headers.get("Content-Length", 0)); params = {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode()).items()}
        if method == "getMe":
            return self.reply({"ok": True, "result": {"id": 1, "username": "wa_v2_mock_bot"}})
        if method == "getUpdates":
            with lock:
                item = queue_.pop(0) if queue_ else None
                if item: state["update_id"] += 1
            if not item:
                time.sleep(2); return self.reply({"ok": True, "result": []})
            upd = {"update_id": state["update_id"]}
            if "_callback" in item: upd["callback_query"] = item["_callback"]
            else: upd["message"] = item
            return self.reply({"ok": True, "result": [upd]})
        if method == "getFile":
            return self.reply({"ok": True, "result": {"file_id": "F1", "file_path": "music/" + MEDIA.name}})
        if method in ("sendMessage", "sendVideo", "sendPhoto", "answerCallbackQuery", "editMessageReplyMarkup"):
            with lock:
                state["message_id"] += 1; mid = state["message_id"]
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(t=round(time.time(), 1), method=method, message_id=mid, **params), ensure_ascii=False) + "\n")
            if method == "sendVideo":
                with lock: enqueue_feedback(params, mid)
            if method == "sendMessage":
                with lock: enqueue_plan(params, mid)
            return self.reply({"ok": True, "result": True if method not in ("sendMessage", "sendVideo", "sendPhoto") else {"message_id": mid}})
        self.reply({"ok": False, "description": "unknown " + method}, 400)

ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
