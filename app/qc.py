"""Quality gate before anything is delivered. Catches the failure classes the
user has hit before: audio drift, decode errors, wrong duration, loudness."""
import json, subprocess
from pathlib import Path
from dataclasses import dataclass, field

@dataclass
class QcReport:
    passed: bool
    checks: dict = field(default_factory=dict)
    failures: list = field(default_factory=list)

def _probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {r.stderr[-500:]}")
    return json.loads(r.stdout)

def qc(output: Path, expected_duration: float, duration_tolerance: float = 0.5) -> QcReport:
    rep = QcReport(passed=True)
    info = _probe(output)
    streams = {s["codec_type"]: s for s in info["streams"]}
    rep.checks["has_video"] = "video" in streams
    rep.checks["has_audio"] = "audio" in streams

    dur = float(info["format"]["duration"])
    rep.checks["duration"] = dur
    if abs(dur - expected_duration) > duration_tolerance:
        rep.failures.append(f"duration {dur:.2f}s vs expected {expected_duration:.2f}s")

    # full decode pass (audio+video) — catches corruption mid-file
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(output), "-f", "null", "-"], capture_output=True, text=True)
    rep.checks["decode_errors"] = r.stderr.strip()[:500]
    if r.stderr.strip():
        rep.failures.append("decode errors during full pass")

    # integrated loudness
    r = subprocess.run(["ffmpeg", "-i", str(output), "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    try:
        tail = r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1]
        loud = json.loads(tail)
        rep.checks["integrated_lufs"] = float(loud["input_i"])
        rep.checks["true_peak"] = float(loud["input_tp"])
    except (ValueError, KeyError, json.JSONDecodeError):
        rep.failures.append("loudness measurement failed")

    # audio/video stream duration mismatch = drift risk (past failure class)
    if "video" in streams and "audio" in streams:
        vd = float(streams["video"].get("duration", dur)); ad = float(streams["audio"].get("duration", dur))
        rep.checks["av_stream_gap_s"] = abs(vd - ad)
        if abs(vd - ad) > 0.35:
            rep.failures.append(f"A/V stream duration gap {abs(vd-ad):.2f}s (drift risk)")

    for k in ("has_video", "has_audio"):
        if not rep.checks[k]:
            rep.failures.append(k)
    rep.passed = not rep.failures
    return rep
