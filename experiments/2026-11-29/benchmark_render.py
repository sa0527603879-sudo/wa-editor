"""Portable, sequential render benchmark; no paid APIs. Run from any cwd."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

STYLES = ("luxury-minimal", "viral-bold", "cinematic")
ROOT = Path(__file__).resolve().parents[2]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public-dir", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--styles", nargs="+", choices=STYLES, default=list(STYLES))
    p.add_argument("--variants", nargs="+", choices=("original", "no-picture-fx"), default=["original"])
    p.add_argument("--frames", help="Inclusive frame range, e.g. 0-59; omit for full video")
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--concurrency", type=int, default=2)
    p.add_argument("--timeout", type=int, default=900, help="Seconds per render")
    a = p.parse_args()
    if not 0 < a.scale <= 1 or a.concurrency < 1 or a.timeout < 1:
        p.error("Invalid scale, concurrency or timeout")
    if a.frames:
        try:
            start, end = map(int, a.frames.split("-"))
            assert 0 <= start <= end
        except (ValueError, AssertionError):
            p.error("--frames must be an inclusive range, e.g. 0-59")
    pub, out = a.public_dir.resolve(), a.out.resolve()
    if not pub.is_dir():
        p.error(f"Missing public directory: {pub}")
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, RENDER_CONCURRENCY=str(a.concurrency))
    env.pop("FRAMES", None)
    if a.frames:
        env["FRAMES"] = a.frames
    report = []
    for style in a.styles:
        for variant in a.variants:
            tl = json.loads((Path(__file__).parent / f"{style}.json").read_text())
            media = [c["src"] for c in tl.get("clips", [])]
            media += [tl[k]["src"] for k in ("audio", "music") if tl.get(k)]
            missing = [s for s in media if not (pub / s).is_file()]
            if missing:
                p.error(f"Missing media for {style}: {missing}")
            if a.frames and end >= round(tl["duration"] * tl["fps"]):
                p.error(f"Frame range exceeds {style} duration")
            if variant == "no-picture-fx":
                # Diagnostic only: changes the look; never a substitute for final output.
                tl["tokens"].setdefault("look", {})["enabled"] = False
            label = f"{style}-{variant}"
            dest, timeline, log = (out / f"{label}{suffix}" for suffix in (".mp4", ".json", ".log"))
            dest.unlink(missing_ok=True)
            timeline.write_text(json.dumps(tl, ensure_ascii=False), encoding="utf-8")
            t0 = time.monotonic()
            status = "failed"
            try:
                with log.open("w", encoding="utf-8") as f:
                    r = subprocess.run(["node", "scripts/render.mjs", str(timeline), str(dest), str(pub), str(a.scale)],
                                       cwd=ROOT / "render", env=env, stdout=f, stderr=subprocess.STDOUT, timeout=a.timeout)
                if r.returncode == 0 and dest.is_file() and dest.stat().st_size:
                    status = "ok"
            except subprocess.TimeoutExpired:
                status = "timeout"
            except OSError as exc:
                log.write_text(str(exc), encoding="utf-8")
            row = dict(style=style, variant=variant, status=status, seconds=round(time.monotonic() - t0, 2),
                       frames=a.frames or "all", scale=a.scale, concurrency=a.concurrency, log=log.name)
            report.append(row)
            (out / "benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(row), flush=True)
    return int(any(r["status"] != "ok" for r in report))


if __name__ == "__main__":
    sys.exit(main())
