"""Project persistence. Every project is a folder; prefs/templates live in a
git-versioned directory so the agent's learned style survives any server or
model change. Nothing is ever auto-deleted."""
import json, subprocess, shutil
from pathlib import Path
from datetime import datetime, timezone

class Store:
    def __init__(self, data_dir: Path):
        self.root = data_dir
        self.projects = data_dir / "projects"
        self.prefs = data_dir / "prefs"
        self.projects.mkdir(parents=True, exist_ok=True)
        self.prefs.mkdir(parents=True, exist_ok=True)
        if not (self.prefs / ".git").exists():
            subprocess.run(["git", "init"], cwd=self.prefs, capture_output=True)

    def new_project(self, prefix: str = "edit") -> Path:
        pid = f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
        p = self.projects / pid
        p.mkdir(parents=True)
        return p

    def save_json(self, project_dir: Path, name: str, obj) -> Path:
        p = project_dir / name
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return p

    def commit_prefs(self, message: str):
        subprocess.run(["git", "add", "-A"], cwd=self.prefs, capture_output=True)
        subprocess.run(["git", "-c", "user.email=editor@local", "-c", "user.name=wa-editor",
                        "commit", "-m", message], cwd=self.prefs, capture_output=True)

    def disk_free_gb(self) -> float:
        return shutil.disk_usage(self.root).free / 1e9
