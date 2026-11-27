"""Deterministic render engine: executes an EDL with ffmpeg. All text via
libass (captions.py). Audio: original + ducked music + placed SFX."""
import subprocess
from pathlib import Path
from .edl import EditDecisionList
from .captions import build_ass
from .library import Library

def _run(cmd: list) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-2000:]}")
    return r

def render(edl: EditDecisionList, source: Path, workdir: Path, library: Library, out: Path) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    ass = build_ass(edl, workdir / "captions.ass")

    # 1) cut + speed-adjust + concat segments into one intermediate
    parts = []
    for i, s in enumerate(edl.segments):
        p = workdir / f"part{i}.mp4"
        vf = f"setpts=PTS/{s.speed},scale={edl.target_width}:{edl.target_height}:force_original_aspect_ratio=increase,crop={edl.target_width}:{edl.target_height},fps={edl.fps}"
        af = f"atempo={s.speed}" if s.speed != 1.0 else "acopy"
        cmd = ["ffmpeg", "-y", "-ss", str(s.source_start), "-to", str(s.source_end), "-i", str(source),
               "-vf", vf, "-af", af, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(p)]
        _run(cmd)
        parts.append(p)
    concat_list = workdir / "concat.txt"
    concat_list.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    video = workdir / "video_base.mp4"
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(video)])

    # 1b) optional punch-in zooms (only when the EDL has them), BEFORE captions
    # so on-screen text never scales with the picture
    if edl.zooms:
        zexpr = "+".join(f"{z.amount}*between(t,{z.start},{z.start + z.duration})*max(0,1-(t-{z.start})/{z.duration})" for z in edl.zooms)
        zoomed = workdir / "video_zoomed.mp4"
        W, H = edl.target_width, edl.target_height
        _run(["ffmpeg", "-y", "-i", str(video), "-vf",
              f"scale=w='trunc({W}*(1+{zexpr})/2)*2':h='trunc({H}*(1+{zexpr})/2)*2':eval=frame,crop={W}:{H}",
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", str(zoomed)])
        video = zoomed

    # 2) burn captions/overlays
    captioned = workdir / "video_captioned.mp4"
    _run(["ffmpeg", "-y", "-i", str(video), "-vf", f"ass={ass}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", str(captioned)])

    # 3) audio mix: original + music (ducked via sidechain) + sfx placements
    inputs = ["-i", str(captioned)]
    filters = []
    mix_inputs = ["[0:a]"]
    n = 1
    if edl.audio.music_id:
        music = library.path_of(edl.audio.music_id)
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        vol = 10 ** (edl.audio.music_gain_db / 20)
        if edl.audio.duck_under_speech:
            filters.append(f"[{n}:a]volume={vol:.3f}[mus]")
            filters.append(f"[0:a][mus]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400[mix0]")
            mix_inputs = ["[mix0]"]
        else:
            filters.append(f"[{n}:a]volume={vol:.3f}[mus]")
            mix_inputs.append("[mus]")
        n += 1
    for j, sfx in enumerate(edl.audio.sfx):
        p = library.path_of(sfx.sfx_id)
        delay_ms = int(sfx.at * 1000)
        vol = 10 ** (sfx.gain_db / 20)
        inputs += ["-i", str(p)]
        filters.append(f"[{n}:a]adelay={delay_ms}|{delay_ms},volume={vol:.3f}[sfx{j}]")
        mix_inputs.append(f"[sfx{j}]")
        n += 1
    filters.append("".join(mix_inputs) + f"amix=inputs={len(mix_inputs)}:normalize=0,alimiter=limit=0.95,loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
    _run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
          "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
          "-t", f"{edl.expected_duration:.3f}", str(out)])
    return out
