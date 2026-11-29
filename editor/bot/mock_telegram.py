"""Minimal Telegram Bot API mock for end-to-end tests of the test bot (no network, no token).
Usage: python3 -m editor.bot.mock_telegram <port> <media_file> "<caption>" <out_dir>
Serves one audio message from the owner, then records everything the bot sends into out_dir."""
import json, sys, time, shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from email.parser import BytesParser
from email.policy import HTTP

PORT, MEDIA, CAPTION, OUT = int(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
OUT.mkdir(parents=True, exist_ok=True); LOG = OUT / "sent.jsonl"; served = {"done": False}
OWNER = 8589910216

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
                else:
                    params[name] = data.decode()
        else:
            n = int(self.headers.get("Content-Length", 0)); params = {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode()).items()}
        if method == "getMe":
            return self.reply({"ok": True, "result": {"id": 1, "username": "wa_v2_mock_bot"}})
        if method == "getUpdates":
            if served["done"]:
                time.sleep(2); return self.reply({"ok": True, "result": []})
            served["done"] = True
            msg = {"message_id": 1, "from": {"id": OWNER}, "chat": {"id": OWNER}, "caption": CAPTION,
                   "audio": {"file_id": "F1", "file_name": MEDIA.name, "file_size": MEDIA.stat().st_size}}
            return self.reply({"ok": True, "result": [{"update_id": 1, "message": msg}]})
        if method == "getFile":
            return self.reply({"ok": True, "result": {"file_id": "F1", "file_path": "music/" + MEDIA.name}})
        if method in ("sendMessage", "sendVideo"):
            with open(LOG, "a") as f: f.write(json.dumps(dict(t=round(time.time(), 1), method=method, **params), ensure_ascii=False) + "\n")
            return self.reply({"ok": True, "result": {"message_id": 99}})
        self.reply({"ok": False, "description": "unknown " + method}, 400)

ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
