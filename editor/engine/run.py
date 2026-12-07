"""Engine entry point: build -> pre-render QA (fix up to 3 times) -> mix -> render -> post-render QA.

  python -m editor.engine.run talking --src raw.mp4 --index raw.index.json --sep sep/ --out out/ [--preset dark_edison_studio]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

import numpy as np

from editor.engine import mix as mixer, qa_studio, talking_head

ROOT = Path(__file__).resolve().parents[2]
_np = lambda o: o.item() if hasattr(o, "item") else str(o)


def render(tl_path: Path, out_mp4: Path, pub: Path, frames: str | None = None) -> dict:
    import os
    env = dict(os.environ)
    if frames:
        env["FRAMES"] = frames
    r = subprocess.run(["node", "scripts/render.mjs", str(Path(tl_path).resolve()), str(Path(out_mp4).resolve()), str(Path(pub).resolve())], cwd=ROOT / "render",
                       capture_output=True, text=True, errors="replace", env=env)
    if r.returncode:
        raise RuntimeError(r.stderr[-3000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def talking(src: str, index_path: str, sep: str, out: str, preset: str = "dark_edison_studio", seed: int = 7,
            music_folder: str = "05_Talking_Head_Clean_Bed", do_render: bool = True) -> dict:
    t0 = time.time()
    index = json.loads(Path(index_path).read_text(encoding="utf-8"))
    words = index["asr"]["words"]
    masks = np.load(Path(sep) / "masks_small.npy")
    outd = Path(out); outd.mkdir(parents=True, exist_ok=True)
    fix, margin, log = {"comp": {}}, talking_head.MARGIN, []
    for it in range(4):   # first build + up to 3 fix iterations
        tl = talking_head.build(src, index, sep, out, preset, seed, music_folder, margin=margin, fix=fix)
        q = qa_studio.pre(tl, masks, words)
        log.append({"iter": it, "margin": margin, "fix": {str(k): v for k, v in fix["comp"].items()}, "pre": q})
        if q["pass"]:
            break
        # fixes: type over the subject -> that beat becomes 'above' (most room) and the safety margin grows
        for iss in q["geometry"]["issues"]:
            item = tl["type"][iss["item"]]
            k = next(b["k"] for b in tl["beats"] if abs(b["s"] - item["s"]) < 0.06 or b["s"] <= item["s"] + 0.05 <= b["e"])
            fix["comp"][k] = "above" if item["comp"] != "above" else "depth_top"
        margin += 16
        if not q["sound"]["sfx_share_ok"] or not q["sound"]["sfx_peak_on_cut"]:
            seed += 1
    tl_path = outd / "timeline.json"
    snd = tl["sound"]
    m = mixer.mix(src, tl["segments"], str(outd / "mix.m4a"), tl["duration"], music=snd["music"],
                  sfx=[{"path": x["path"], "at": x["at"], "gain_db": x["gain_db"]} for x in snd["sfx"]])
    tl_path.write_text(json.dumps(tl, ensure_ascii=False, indent=1, default=_np), encoding="utf-8")
    res = {"timeline": str(tl_path), "mix": m, "qa_iterations": log, "build_s": round(time.time() - t0, 1)}
    if do_render:
        mp4 = outd / "reel.mp4"
        res["render"] = render(tl_path, mp4, outd)
        res["post"] = qa_studio.post(str(mp4), str(outd), tl, str(outd / "subject_seq"))
        res["pass"] = log[-1]["pre"]["pass"] and res["post"]["pass"]
    (outd / "qa.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=_np), encoding="utf-8")
    return res


def fashion_run(sources: list[str], out: str, music_folder: str = "01_Luxury_Fashion_Runway", track_id: str | None = None,
                bars: int = 8, preset: str = "paris_night", seed: int = 11, overlays: list[str] | None = None, do_render: bool = True) -> dict:
    from editor.engine import fashion
    t0 = time.time()
    outd = Path(out); outd.mkdir(parents=True, exist_ok=True)
    log = []
    for it in range(4):
        tl = fashion.build(sources, out, music_folder, track_id, bars, preset, seed + it, overlays)
        q = qa_studio.visual_pre(tl)
        log.append({"iter": it, "seed": seed + it, "pre": q})
        if q["pass"]:
            break
    snd = tl["sound"]
    m = mixer.mix(None, [], str(outd / "mix.m4a"), tl["duration"], music=snd["music"],
                  sfx=[{"path": x["path"], "at": x["at"], "gain_db": x["gain_db"]} for x in snd["sfx"]])
    tl_path = outd / "timeline.json"
    tl_path.write_text(json.dumps(tl, ensure_ascii=False, indent=1, default=_np), encoding="utf-8")
    res = {"timeline": str(tl_path), "mix": m, "qa_iterations": log, "build_s": round(time.time() - t0, 1)}
    if do_render:
        mp4 = outd / "reel.mp4"
        res["render"] = render(tl_path, mp4, outd)
        res["post"] = qa_studio.post(str(mp4), str(outd), tl)
        res["pass"] = log[-1]["pre"]["pass"] and res["post"]["pass"]
    (outd / "qa.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=_np), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["talking", "fashion"])
    ap.add_argument("--src", nargs="+", required=True); ap.add_argument("--index"); ap.add_argument("--sep")
    ap.add_argument("--overlays", nargs="*", default=[]); ap.add_argument("--track"); ap.add_argument("--bars", type=int, default=8)
    ap.add_argument("--out", required=True); ap.add_argument("--preset", default="dark_edison_studio"); ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--music", default="05_Talking_Head_Clean_Bed"); ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    if a.mode == "fashion":
        r = fashion_run(a.src, a.out, a.music if a.music != "05_Talking_Head_Clean_Bed" else "01_Luxury_Fashion_Runway", a.track, a.bars,
                        a.preset if a.preset != "dark_edison_studio" else "paris_night", a.seed, a.overlays, not a.no_render)
        print(json.dumps({k: v for k, v in r.items() if k != "qa_iterations"}, ensure_ascii=False, indent=1, default=_np))
        print(json.dumps([{"iter": x["iter"], "pre": x["pre"]} for x in r["qa_iterations"]], ensure_ascii=False, indent=1, default=_np))
        raise SystemExit(0)
    r = talking(a.src[0], a.index, a.sep, a.out, a.preset, a.seed, a.music, not a.no_render)
    print(json.dumps({k: v for k, v in r.items() if k != "qa_iterations"}, ensure_ascii=False, indent=1, default=_np))
    print(json.dumps([{"iter": x["iter"], "pass": x["pre"]["pass"], "geom": x["pre"]["geometry"]["issues"][:4],
                       "glyphs": x["pre"]["glyphs_missing"], "order": x["pre"]["order"], "sound": x["pre"]["sound"]} for x in r["qa_iterations"]],
                     ensure_ascii=False, indent=1, default=_np))
