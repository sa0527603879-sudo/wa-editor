"""Buffer API client: one upload, one post per connected channel (Instagram reel, YouTube Short/video, TikTok).

Why Buffer: the owner's free Buffer plan covers exactly 3 channels, and Buffer is an approved TikTok/YouTube/Instagram
partner, so the bot avoids TikTok's audit (unaudited apps can only post privately) and per-network developer apps.
Key: BUFFER_API_KEY in the environment only (created by the owner at publish.buffer.com/settings/api). Never log it.

GraphQL endpoint https://api.buffer.com, uploads at https://uploads.buffer.com (tus; one request up to 100 MB).
Free plan limits (2026-12): 150 requests / 15 min, 600 / day. One publish = ~1 upload + ~3 posts + a few status reads."""
import base64, os, time
from pathlib import Path
import httpx

API = os.environ.get("BUFFER_API_BASE", "https://api.buffer.com").rstrip("/")
UPLOADS = os.environ.get("BUFFER_UPLOADS_BASE", "https://uploads.buffer.com").rstrip("/")
SINGLE_UPLOAD_MAX = 100 * 1024 * 1024
SUPPORTED = {"instagram", "youtube", "tiktok"}
UPLOAD_POLL_S = 5.0   # Buffer asks for 5 s before the first status read, then back-off up to 60 s

class BufferError(RuntimeError):
    pass

class Buffer:
    def __init__(self, key: str | None = None, transport: httpx.BaseTransport | None = None):
        self.key = key if key is not None else os.environ.get("BUFFER_API_KEY", "")
        if not self.key:
            raise BufferError("BUFFER_API_KEY is not set")
        self.c = httpx.Client(timeout=120, transport=transport, headers={"Authorization": f"Bearer {self.key}"})
        self._org = None

    def gql(self, query: str, variables: dict | None = None) -> dict:
        r = self.c.post(API, json={"query": query, "variables": variables or {}})
        if r.status_code == 401:
            raise BufferError("Buffer refused the API key (401)")
        r.raise_for_status(); d = r.json()
        if d.get("errors"):
            raise BufferError("; ".join(e.get("message", "?") for e in d["errors"])[:500])
        return d["data"]

    def organization_id(self) -> str:
        if not self._org:
            orgs = self.gql("query { account { organizations { id name } } }")["account"]["organizations"]
            if not orgs:
                raise BufferError("no Buffer organization on this account")
            self._org = os.environ.get("BUFFER_ORG_ID") or orgs[0]["id"]
        return self._org

    def channels(self) -> list[dict]:
        """Connected channels the bot can post to: [{id, service, name}], Instagram/YouTube/TikTok only."""
        q = "query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name displayName service isQueuePaused } }"
        out = []
        for ch in self.gql(q, {"o": self.organization_id()})["channels"]:
            if ch.get("service") in SUPPORTED:
                out.append(dict(id=ch["id"], service=ch["service"], name=ch.get("displayName") or ch.get("name") or ch["service"]))
        return out

    def upload(self, path: Path, poll_s: float | None = None, max_wait_s: float = 600) -> str:
        """Upload a local video in one tus request and wait until Buffer marks it ready. Returns the asset id."""
        path = Path(path); size = path.stat().st_size
        if size > SINGLE_UPLOAD_MAX:
            raise BufferError(f"file is {size / 2**20:.0f} MB; the single upload limit is 100 MB")
        b64 = lambda s: base64.b64encode(s.encode()).decode()
        meta = f"filename {b64(path.name)},organizationId {b64(self.organization_id())}"
        headers = {"Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
                   "Upload-Length": str(size), "Upload-Metadata": meta}
        with open(path, "rb") as f:
            r = self.c.post(f"{UPLOADS}/uploads", content=f.read(), headers=headers, timeout=900)
        if r.status_code not in (200, 201):
            raise BufferError(f"upload refused ({r.status_code}): {r.text[:300]}")
        asset = r.json(); aid = asset["id"]; status = asset.get("status", "ready"); t0 = time.time(); wait = UPLOAD_POLL_S if poll_s is None else poll_s
        q = "query($o: OrganizationId!, $ids: [AssetId!]!) { assets(input: {organizationId: $o, ids: $ids}) { edges { node { id status } } } }"
        while status == "processing":
            if time.time() - t0 > max_wait_s:
                raise BufferError("Buffer is still processing the video after 10 minutes")
            time.sleep(wait); wait = min(60, wait * 1.5)
            edges = self.gql(q, {"o": self.organization_id(), "ids": [aid]})["assets"]["edges"]
            status = edges[0]["node"]["status"] if edges else "processing"
        if status != "ready":
            raise BufferError(f"Buffer could not read the video (status {status})")
        return aid

    def create_post(self, channel_id: str, text: str, asset_id: str, metadata: dict, mode: str = "shareNow") -> str:
        q = """mutation($in: CreatePostInput!) { createPost(input: $in) {
                 ... on PostActionSuccess { post { id status } }
                 ... on MutationError { message } } }"""
        inp = dict(channelId=channel_id, text=text, schedulingType="automatic", mode=mode,
                   assets=[{"video": {"id": asset_id}}], metadata=metadata)
        res = self.gql(q, {"in": inp})["createPost"]
        if "post" not in res:
            raise BufferError(res.get("message") or "Buffer refused the post")
        return res["post"]["id"]

    def post_status(self, post_id: str) -> dict:
        q = "query($id: PostId!) { post(input: {id: $id}) { id status externalLink error { message } } }"
        p = self.gql(q, {"id": post_id})["post"]
        return dict(status=p.get("status"), link=p.get("externalLink"), error=(p.get("error") or {}).get("message"))

def metadata_for(service: str, title: str, vertical_short: bool) -> dict:
    """Per-network settings Buffer requires (see the Buffer create_post requirements)."""
    if service == "instagram":
        return {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    if service == "youtube":
        return {"youtube": {"type": "short" if vertical_short else "regularVideo", "title": title[:100] or "סרטון חדש",
                            "categoryId": os.environ.get("WA_YT_CATEGORY", "22"), "privacy": "public", "madeForKids": False}}
    if service == "tiktok":
        return {"tiktok": {}}
    return {}
