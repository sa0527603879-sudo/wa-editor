# v2 plan (approved direction, 2026-11-29)

Full plan with rationale (Hebrew): https://claude.ai/artifact/Pb6j8RW4HKUo3v3aVkJv98 (owner-private).
This file is the working summary plus the owner's later adjustments.

## Owner adjustments after the plan (2026-11-29)
1. Work autonomously; approval only for money, security, significant production changes.
2. Reach a working end-to-end autonomous editor as early as possible: start with a small toolbox, connect the
   Director to Telegram early, then widen.
3. No owner footage for now: build an independent licensed corpus, Hebrew and English.
4. Podcast-to-reels at a high level is a top priority: moment selection, context, hooks, creative editing.
5. Do not fix the model mix up front: compare and choose by measured quality and cost.
6. Owner works alone (Remotion free licence applies).
7. Caption bug fix approved after backup and tests (done: PR #1, not deployed).
8. No server upgrades. Gemini up to $5/month acceptable in principle; activation needs explicit approval.
9. Keys/permissions only through the secure interface.
10. Keep progress docs so any session continues where the last stopped.
11. Deliver real videos (including failures) at every significant step.
12. Add the Art Direction & Anti-AI-Slop layer (docs/v2/ART_DIRECTION.md) without delaying the working product.

## Architecture (unchanged in principle)
Telegram intake → Job orchestrator → Media index (ASR+words, diarization, shots, faces/tracks, audio, beats)
→ Director (concept → Art Director picks language + tokens → assembly via validated tool ops)
→ Remotion preview → critics (rules + design rubric + VLM on frames) → patch ops (≤2 loops)
→ final render + mix → QC → delivery. Text on screen comes only from verified ASR words.

## Code layout (v2)
- `app/` live bot (kept; gradually switched to the new pipeline).
- `editor/` new Python package: `index/`, `director/`, `artdirect/`, `critic/`, `orchestrator/`, `podcast/`, `corpus/`, `evals/`.
- `render/` new Remotion project (replaces `exp/remotion`): primitives read design tokens.
- `design/` data: font catalog, design languages, anti-slop rules, references.
- `catalog/` generated visual catalog (not hand-made).
- `exp/` Instinct's experiment, kept for reference until replaced.

## Milestones (re-ordered for an early end-to-end)
- **M0 Foundation**: corpus fetcher with licence manifest, eval harness + review page, CI, pinned deps.
- **M1 Thin vertical slice (talking-head reel + podcast clip)**: minimal index (ASR words, shots, MediaPipe faces,
  loudness), 6-8 primitives, Art Direction v1 (fonts, tokens, 3-4 languages, anti-slop validator),
  Director v1, rule critic, Telegram (test bot or local mock). Real videos out.
- **M2 Model bake-off + self-correction**: compare model mixes on the eval set (quality × cost), design critic with
  VLM, patch loop.
- **M3 Podcast-to-reels depth**: diarization, moment mining with context, hooks, speaker reframing, series identity.
- **M4 Breadth**: more primitives, music + beat sync, B-roll, masks, grading looks, more languages.
- **M5 Taste + production**: learn from owner's liked videos and rejections, cost tuning, production cutover.

## Quality metrics
See the artifact for the full table. Primary KPI: share of outputs the owner would publish as-is.
Automatic gates: 0 invented caption text, 100% Hebrew word order (OCR), 0 text-on-face frames, safe zones,
-14±1 LUFS, no unintended black frames, anti-slop rule violations = 0.
