"""Orchestrator: intake -> transcribe -> plan -> render -> QC -> deliver.
Every stage saves its artifact into the project folder (nothing overwrites
the user's source)."""
import json
from pathlib import Path
from .config import settings
from .store import Store
from .transcribe import transcribe, Transcript, Segment
from .planner import plan
from .render import render
from .qc import qc
from .library import Library
from .edl import EditDecisionList
import subprocess, json as _json

def probe_duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(path)], capture_output=True, text=True)
    return float(r.stdout.strip())

def run_edit(source_video: Path, instruction_text: str, data_dir: Path,
             transcript_override: Transcript = None) -> dict:
    store = Store(data_dir)
    library = Library(Path(__file__).parent.parent / "library")
    project = store.new_project()
    # protect the source: copy in, never mutate the original path
    src = project / ("source" + source_video.suffix)
    src.write_bytes(Path(source_video).read_bytes())

    if transcript_override is not None:
        transcript = transcript_override
        transcript_source = "manual-override"  # corrected by hand; NOT model accuracy evidence
    else:
        transcript = transcribe(src, settings.whisper_model, settings.whisper_compute)
        transcript_source = f"model:{settings.whisper_model}"
    store.save_json(project, "transcript.json",
                    {"language": transcript.language,
                     "transcript_source": transcript_source,
                     "segments": [{"start": s.start, "end": s.end, "text": s.text} for s in transcript.segments]})

    dur = probe_duration(src)
    recipe = None
    recipe_path = data_dir / "prefs" / "style-templates" / "default.json"
    if recipe_path.exists():
        from .reference import StyleRecipe
        recipe = StyleRecipe(**json.loads(recipe_path.read_text()))
    from .reference import detect_cuts
    cuts = detect_cuts(src)
    store.save_json(project, "scene_cuts.json", {"cuts": cuts})
    spend_info = None
    if settings.anthropic_key:
        from .spend import DollarSpendCap
        cap = DollarSpendCap(data_dir)
        cap.gate(settings.claude_model)
        edl, usage = plan(project.name, dur, transcript, instruction_text, library,
                          api_key=settings.anthropic_key, model=settings.claude_model, scene_cuts=cuts, recipe=recipe)
        if usage:
            spend_info = {"usd": cap.record(settings.claude_model, usage.get("input_tokens", 0), usage.get("output_tokens", 0))}
    else:
        edl, _ = plan(project.name, dur, transcript, instruction_text, library)
    store.save_json(project, "edl.json", json.loads(edl.model_dump_json()))

    out = project / "output.mp4"
    render(edl, src, project / "work", library, out)
    report = qc(out, edl.expected_duration)
    store.save_json(project, "qc.json", report.checks | {"failures": report.failures, "passed": report.passed})
    return {"project": str(project), "output": str(out), "qc_passed": report.passed,
            "qc": report.checks, "failures": report.failures, "edl": json.loads(edl.model_dump_json()),
            "spend": spend_info}
