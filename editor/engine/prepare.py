"""Everything the studio engine needs from a raw clip besides the word index, in one call (cached per folder).

  separation(src, sep_dir) -> sep_dir/subject.webm, boxes.json, masks_small.npy, plate_raw.png
                              + sep_dir/../plates/plate_<preset>.png
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from PIL import Image

from editor.fx import studio, subject


def separation(src: str, sep_dir: str, preset_id: str = "dark_edison_studio") -> dict:
    sep = Path(sep_dir); sep.mkdir(parents=True, exist_ok=True)
    stamp = sep / "prepare.json"
    if stamp.exists():
        done = json.loads(stamp.read_text(encoding="utf-8"))
        if done.get("src_size") == Path(src).stat().st_size and done.get("preset") == preset_id:
            return done
    t0 = time.time()
    done_sep = all((sep / f).exists() for f in ("subject.webm", "boxes.json", "plate_frames.npy", "plate_masks.npy"))
    if done_sep:   # resume after a later step failed: the separation itself is the slow part
        b = json.loads((sep / "boxes.json").read_text(encoding="utf-8"))
        info = {"frames": len(b["boxes"]), "w": b["w"], "h": b["h"]}
    else:
        info = subject.separate(src, str(sep))
    t1 = time.time()
    subject.small_masks(str(sep / "subject.webm"), str(sep / "masks_small.npy"))
    raw = subject.clean_plate(str(sep))
    Image.fromarray(raw).save(sep / "plate_raw.png")   # PIL: cv2.imwrite silently fails on non-ASCII paths on Windows
    plates = studio.build_plates(str(sep / "plate_raw.png"), str(sep.parent / "plates"), ids=[preset_id])
    res = {"src_size": Path(src).stat().st_size, "preset": preset_id, "frames": info["frames"], "w": info["w"], "h": info["h"],
           "separate_s": round(t1 - t0, 1), "resumed": done_sep, "total_s": round(time.time() - t0, 1), "plate": plates[preset_id]}
    stamp.write_text(json.dumps(res), encoding="utf-8")
    return res
