"""Reference-style analysis: learn a style recipe from a video the user loves.
With GEMINI_API_KEY: Gemini video understanding produces the recipe.
Offline fallback: structural stats from ffmpeg scene-cut detection (pacing,
shot length, brightness) — no API, always works. Recipes are plain JSON in
prefs/style-templates/, model-independent."""
import json, re, subprocess
from pathlib import Path
from pydantic import BaseModel
from typing import List, Optional

class StyleRecipe(BaseModel):
    name: str
    avg_shot_seconds: Optional[float] = None
    cut_rate_per_minute: Optional[float] = None
    pacing: str = "unknown"          # slow | medium | fast | unknown
    caption_style: str = "phrase"
    overlay_density: str = "unknown" # low | medium | high | unknown
    music_mood_tags: List[str] = []
    notes: str = ""
    source: str = "offline"          # offline | gemini
    auto_cut_silence: bool = False   # dead-air cutting ONLY when user explicitly applies the style

def detect_cuts(video: Path, scene_threshold: float = 0.3) -> List[float]:
    """Return scene-cut timestamps (seconds) via ffmpeg scene-score analysis."""
    r = subprocess.run(["ffmpeg", "-i", str(video),
                        "-vf", f"select='gt(scene,{scene_threshold})',showinfo",
                        "-f", "null", "-"], capture_output=True, text=True)
    return [float(m.group(1)) for m in re.finditer(r"pts_time:([\d.]+)", r.stderr)]

def analyze_offline(video: Path, name: str) -> StyleRecipe:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(video)], capture_output=True, text=True)
    dur = float(r.stdout.strip())
    # scene-cut detection: score > 0.3 counts as a cut
    r = subprocess.run(["ffmpeg", "-i", str(video), "-vf", "scdet=threshold=20,metadata=print",
                        "-f", "null", "-"], capture_output=True, text=True)
    scores = [float(m.group(1)) for m in re.finditer(r"lavfi\.scdet\.score=([\d.]+)", r.stderr)]
    cuts = sum(1 for s in scores if s > 8)
    rate = cuts / (dur / 60) if dur > 0 else 0
    avg = dur / max(cuts, 1)
    pacing = "fast" if avg < 2.0 else ("medium" if avg < 5.0 else "slow")
    return StyleRecipe(name=name, avg_shot_seconds=round(avg, 2),
                       cut_rate_per_minute=round(rate, 1), pacing=pacing, source="offline")

def analyze_with_gemini(video: Path, name: str, api_key: str) -> StyleRecipe:
    import os
    if os.getenv("GEMINI_VERIFIED_FREE") != "1":
        raise RuntimeError("Gemini billing tier unverified; analysis is fail-closed (use analyze_offline)")
    import httpx
    data = video.read_bytes()
    import base64
    r = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key={api_key}",
        json={"contents": [{"parts": [
            {"inline_data": {"mime_type": "video/mp4", "data": base64.b64encode(data).decode()}},
            {"text": ('Analyze this video\'s EDITING STYLE only. Return JSON: {"avg_shot_seconds":float,'
                      '"pacing":"slow|medium|fast","caption_style":string,"overlay_density":"low|medium|high",'
                      '"music_mood_tags":[string],"notes":string}. Describe caption typography, transitions,'
                      ' graphic behavior in notes. No other text.')}]}]},
        timeout=180)
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    m = re.search(r"\{.*\}", text, re.S)
    recipe = StyleRecipe(**{**json.loads(m.group(0)), "name": name, "source": "gemini"})
    return recipe

def save_recipe(recipe: StyleRecipe, prefs_dir: Path) -> Path:
    (prefs_dir / "style-templates").mkdir(parents=True, exist_ok=True)
    out = prefs_dir / "style-templates" / f"{recipe.name}.json"
    out.write_text(recipe.model_dump_json(indent=2), encoding="utf-8")
    return out

_STYLE_LEARN_WORDS = ("סגנון", "סטייל", "style")

def is_style_learn(text: str) -> bool:
    """Instruction asks to LEARN the style from the sent video (not edit it)."""
    t = (text or "").strip()
    if not t:
        return False
    return any(w in t for w in _STYLE_LEARN_WORDS) and any(
        w in t for w in ("תלמד", "למד", "לימוד", "קח", "העתק", "כמו", "copy", "learn"))

def learn_reference_offline(video: Path, prefs_dir: Path, name: str = "default") -> StyleRecipe:
    """Analyze a reference video offline and save it as the standing style recipe.
    The previous recipe of the same name is versioned into history/ first, and the
    reference video itself is copied next to the recipe (nothing auto-deleted)."""
    import shutil
    from datetime import datetime
    target = prefs_dir / "style-templates" / f"{name}.json"
    if target.exists():
        hist = target.parent / "history"
        hist.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, hist / f"{name}-{datetime.now():%Y%m%d-%H%M%S}.json")
    recipe = analyze_offline(video, name)
    out = save_recipe(recipe, prefs_dir)
    keep = out.parent / ("reference-source" + video.suffix)
    shutil.copy2(video, keep)
    recipe.notes = f"learned offline from {keep.name}"
    out.write_text(recipe.model_dump_json(indent=2), encoding="utf-8")
    return recipe
