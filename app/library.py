"""Licensed media library. Every music/SFX file has a manifest entry with a
real license and source URL. No code-generated bleeps — real recordings only."""
import json
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel

class MediaItem(BaseModel):
    id: str
    type: str  # music | sfx
    file: str
    tags: List[str] = []
    description: str = ""
    license: str
    source_url: str

class Library:
    def __init__(self, root: Path):
        self.root = root
        self.manifest_path = root / "manifest.json"
        self.items: List[MediaItem] = [MediaItem(**x) for x in json.loads(self.manifest_path.read_text(encoding="utf-8"))]

    def path_of(self, item_id: str) -> Path:
        for it in self.items:
            if it.id == item_id:
                p = self.root / "media" / it.file
                if not p.exists():
                    raise FileNotFoundError(f"manifest entry {item_id} missing file {p}")
                return p
        raise KeyError(f"no manifest entry: {item_id}")

    def pick_music(self, mood_tags: List[str]) -> Optional[MediaItem]:
        best, best_score = None, -1
        for it in self.items:
            if it.type != "music":
                continue
            score = len(set(it.tags) & set(mood_tags))
            if score > best_score:
                best, best_score = it, score
        return best

    def pick_sfx(self, tag: str) -> Optional[MediaItem]:
        for it in self.items:
            if it.type == "sfx" and tag in it.tags:
                return it
        return None
