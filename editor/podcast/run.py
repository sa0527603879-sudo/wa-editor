"""Podcast/long-form -> reels, end to end (no paid models in this version).
Usage: python3 -m editor.podcast.run <index.json> <source_file_in_public_dir> <lang> <language_id> <out_dir> [n]
Writes per reel: timeline.json, slop.json, reel.mp4 (loudness-mastered), sheet.jpg; plus moments.json."""
import json, os, subprocess, sys, time, shutil
from pathlib import Path
from editor.podcast.moments_heuristic import mine
from editor.reel.build import build
from editor.artdirect import slop

ROOT = Path(__file__).resolve().parents[2]

def master(src: Path, dst: Path, target=-14.0):
    """Two-pass loudnorm to the platform target, true peak -1.5 dBTP."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(src), "-af", f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    j = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    af = (f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
          f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", af, "-ar", "48000", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(dst)], check=True)

def sheet(video: Path, out: Path, n=8):
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], capture_output=True, text=True).stdout)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"fps={n / dur},scale=270:-2,tile={n}x1", "-frames:v", "1", str(out)], check=True)

def main(index_path, src_name, lang, language_id, out_dir, n=4):
    idx = json.loads(Path(index_path).read_text()); out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    pub = out / "public"; pub.mkdir(exist_ok=True)
    src = ROOT / "data" / "corpus" / src_name
    if not (pub / src_name).exists():
        os.link(src, pub / src_name)  # hard link: the Remotion bundler does not follow symlinks into public/
    moments = mine(idx, lang, n=n)
    (out / "moments.json").write_text(json.dumps(moments, ensure_ascii=False, indent=1))
    report = []
    for k, m in enumerate(moments):
        d = out / f"reel{k + 1}"; d.mkdir(exist_ok=True)
        tl = build(idx, m, src_name, lang, language_id)
        (d / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False))
        v = slop.check(tl); (d / "slop.json").write_text(json.dumps(v, indent=1))
        t0 = time.time()
        subprocess.run(["node", "scripts/render.mjs", str(d / "timeline.json"), str(d / "raw.mp4"), str(pub)], cwd=ROOT / "render", check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        master(d / "raw.mp4", d / "reel.mp4"); (d / "raw.mp4").unlink()
        sheet(d / "reel.mp4", d / "sheet.jpg")
        report.append(dict(reel=k + 1, s=m["s"], e=m["e"], score=m["score"], hook=tl["titles"][0]["text"] if tl["titles"] else None,
                           shots=len(tl["clips"]), modes=[c["reframe"]["mode"] for c in tl["clips"]], slop=v, render_s=round(time.time() - t0)))
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    a = sys.argv[1:]; main(*a[:5], n=int(a[5]) if len(a) > 5 else 4)
