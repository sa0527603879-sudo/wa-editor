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

def run_edit_revision(project_dir: Path, instruction_text: str, data_dir: Path) -> dict:
    """Re-edit an EXISTING project with a new instruction. Reuses the project's
    source and its stored transcript (no re-transcription), saves edl-rN.json,
    renders output-rN.mp4. Original artifacts are never deleted."""
    import json as _json
    from .transcribe import Transcript, Segment as TSeg
    project_dir = Path(project_dir)
    store = Store(data_dir)
    library = Library(Path(__file__).parent.parent / "library")
    srcs = list(project_dir.glob("source.*"))
    if not srcs:
        raise RuntimeError("project has no source")
    src = srcs[0]
    tpath = project_dir / "transcript.json"
    if tpath.exists():
        t = _json.loads(tpath.read_text())
        transcript = Transcript(language=t.get("language", "he"),
                                segments=[TSeg(start=x["start"], end=x["end"], text=x["text"])
                                          for x in t.get("segments", [])])
    else:
        transcript = transcribe(src, settings.whisper_model, settings.whisper_compute)
        store.save_json(project_dir, "transcript.json",
                        {"language": transcript.language, "transcript_source": f"model:{settings.whisper_model}",
                         "segments": [{"start": s.start, "end": s.end, "text": s.text} for s in transcript.segments]})
    revision = len(list(project_dir.glob("edl*.json")))
    dur = probe_duration(src)
    from .reference import detect_cuts
    cuts = detect_cuts(src)
    recipe = None
    recipe_path = data_dir / "prefs" / "style-templates" / "default.json"
    if recipe_path.exists():
        from .reference import StyleRecipe
        recipe = StyleRecipe(**_json.loads(recipe_path.read_text()))
    edl, _ = plan(project_dir.name, dur, transcript, instruction_text, library,
                  scene_cuts=cuts, recipe=recipe)
    from .planner import apply_motion
    edl = apply_motion(edl, instruction_text)
    store.save_json(project_dir, "planner.json", {"planner_source": "offline"})
    store.save_json(project_dir, f"edl-r{revision}.json", _json.loads(edl.model_dump_json()))
    out = project_dir / f"output-r{revision}.mp4"
    render(edl, src, project_dir / "work", library, out)
    report = qc(out, edl.expected_duration)
    store.save_json(project_dir, f"qc-r{revision}.json",
                    report.checks | {"failures": report.failures, "passed": report.passed})
    return {"project": str(project_dir), "output": str(out), "qc_passed": report.passed,
            "failures": report.failures, "revision": revision}

def run_edit(source_video: Path, instruction_text: str, data_dir: Path,
             transcript_override: Transcript = None, progress_cb=None) -> dict:
    store = Store(data_dir)
    library = Library(Path(__file__).parent.parent / "library")
    project = store.new_project()
    # protect the source: copy in, never mutate the original path
    src = project / ("source" + source_video.suffix)
    src.write_bytes(Path(source_video).read_bytes())

    def _prog(stage):
        if progress_cb:
            try:
                progress_cb(stage)
            except Exception:
                pass  # progress messaging must never break an edit
    if transcript_override is not None:
        transcript = transcript_override
        transcript_source = "manual-override"  # corrected by hand; NOT model accuracy evidence
    else:
        _prog("transcribe")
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
    import os as _os
    from .spend import DollarSpendCap
    edl = None
    planner_source = "offline"
    # Precedence is approval-gated, never key-gated: paid Claude only with an
    # explicit approval flag; Gemini free only after tier verification. A Gemini
    # quota/error NEVER falls through to paid Claude (separate branches, no catch).
    if settings.anthropic_key and settings.claude_spend_approved:
        from .spend import PromotionalGate, DollarSpendCap
        from .planner import CLAUDE_MAX_OUTPUT_TOKENS, PLANNER_SYSTEM
        gate = PromotionalGate(data_dir, settings.claude_daily_cap_usd, settings.claude_total_cap_usd,
                               promo_expires_at=settings.claude_promo_expires_at,
                               credit_scope=settings.claude_credit_scope,
                               balance_verified_at=settings.claude_balance_verified_at,
                               balance_max_age_hours=settings.claude_balance_max_age_hours)
        # worst-case reservation: real prompt-size estimate (conservative 2 chars/token
        # for dense Hebrew), full max output, current model price; concurrency and
        # failed calls are accounted inside PromotionalGate.
        prompt_chars = (len(PLANNER_SYSTEM) + len(instruction_text)
                        + sum(len(s.text) for s in transcript.segments)
                        + sum(len(m.description or "") + len(" ".join(m.tags or [])) + len(m.id or "") + 40
                              for m in library.items) + 2000)
        est_input = max(60_000, prompt_chars // 2)
        rid = gate.reserve(settings.claude_model, est_input, CLAUDE_MAX_OUTPUT_TOKENS)
        _prog("edit")
        try:
            edl, usage = plan(project.name, dur, transcript, instruction_text, library,
                              api_key=settings.anthropic_key, model=settings.claude_model, scene_cuts=cuts, recipe=recipe)
        except Exception:
            gate.fail(rid)  # unknown billing outcome: keep the worst case as spend
            raise
        planner_source = f"claude:{settings.claude_model}"
        if usage:
            spend_info = {"nominal_usd": gate.settle(rid, settings.claude_model,
                                                     usage.get("input_tokens", 0), usage.get("output_tokens", 0)),
                          "reserved_worst_usd": DollarSpendCap._cost(settings.claude_model, est_input, CLAUDE_MAX_OUTPUT_TOKENS),
                          "credit_scope": settings.claude_credit_scope or "unspecified",
                          "caps": {"daily_usd": settings.claude_daily_cap_usd,
                                   "total_usd": settings.claude_total_cap_usd}}
        else:
            gate.fail(rid)  # no usage returned: stay conservative
    elif settings.gemini_key and _os.getenv("GEMINI_PAID_APPROVED") == "1" and _os.getenv("GEMINI_VERIFIED_FREE") != "1":
        from .spend import PaidGeminiGate
        from .planner import GEMINI_MAX_OUTPUT_TOKENS, PLANNER_SYSTEM
        gate = PaidGeminiGate(data_dir, settings.gemini_paid_total_cap_usd)
        prompt_chars = (len(PLANNER_SYSTEM) + len(instruction_text)
                        + sum(len(s.text) for s in transcript.segments)
                        + sum(len(m.description or "") + len(" ".join(m.tags or [])) + len(m.id or "") + 40
                              for m in library.items) + 2000)
        est_input = max(60_000, prompt_chars // 2)
        rid = gate.reserve(settings.gemini_model, est_input, GEMINI_MAX_OUTPUT_TOKENS)  # raises BEFORE any call
        _prog("edit")
        try:
            edl, usage = plan(project.name, dur, transcript, instruction_text, library,
                              scene_cuts=cuts, recipe=recipe,
                              gemini_key=settings.gemini_key, gemini_model=settings.gemini_model)
        except Exception:
            gate.fail(rid)
            raise
        planner_source = f"gemini-paid:{settings.gemini_model}"
        if usage:
            spend_info = {"nominal_usd": gate.settle(rid, settings.gemini_model,
                                                     usage.get("input_tokens", 0), usage.get("output_tokens", 0)),
                          "reserved_worst_usd": DollarSpendCap._cost(settings.gemini_model, est_input, GEMINI_MAX_OUTPUT_TOKENS),
                          "caps": {"total_usd": settings.gemini_paid_total_cap_usd}, "billing": "paid"}
        else:
            gate.fail(rid)
    elif settings.gemini_key and _os.getenv("GEMINI_VERIFIED_FREE") == "1":
        # free-tier path: allowed only post-verification (flag set by whoever
        # verified the owning account's tier); usage tracked, zero expected cost
        _prog("edit")
        edl, usage = plan(project.name, dur, transcript, instruction_text, library,
                          scene_cuts=cuts, recipe=recipe,
                          gemini_key=settings.gemini_key, gemini_model=settings.gemini_model)
        planner_source = f"gemini:{settings.gemini_model}"
        if usage:
            spend_info = {"gemini_tokens": usage, "usd": 0.0,
                          "free_tier_verified": _os.getenv("GEMINI_VERIFIED_FREE")}
    if edl is None:
        _prog("edit")
        edl, _ = plan(project.name, dur, transcript, instruction_text, library)
    from .planner import apply_motion
    edl = apply_motion(edl, instruction_text)
    store.save_json(project, "planner.json", {"planner_source": planner_source})
    store.save_json(project, "edl.json", json.loads(edl.model_dump_json()))

    out = project / "output.mp4"
    render(edl, src, project / "work", library, out)
    _prog("qc")
    report = qc(out, edl.expected_duration)
    store.save_json(project, "qc.json", report.checks | {"failures": report.failures, "passed": report.passed})
    return {"project": str(project), "output": str(out), "qc_passed": report.passed,
            "qc": report.checks, "failures": report.failures, "edl": json.loads(edl.model_dump_json()),
            "spend": spend_info, "planner_source": planner_source}
