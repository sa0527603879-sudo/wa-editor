"""Load the git-ignored local .env (KEY=VALUE lines) into os.environ without overriding variables already set.
The owner fills .env on his own computer; keys never go into git or chat."""
import os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load(path: Path = ROOT / ".env", force: bool = False) -> list[str]:
    loaded = []
    if not path.exists() or ("pytest" in sys.modules and not force):  # tests must never pick up real keys
        return loaded
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1); k = k.strip().removeprefix("export ").strip(); v = v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v; loaded.append(k)
    return loaded
