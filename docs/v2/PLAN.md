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

13. (2026-11-29, later) Experiment budget: up to $20 from the EXISTING Claude API credit only; start with a round
    of at most $5, review, then continue. No new charges or purchases.
14. Professional Effects Engine, Typography Engine, Creative Intelligence added to the roadmap (below), to be
    integrated gradually without interrupting current work.
15. Anti-slop must not produce boring videos: it prevents cheap design, not creativity. Bold and impressive when
    the content calls for it; clean and premium when it does not.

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

## Expanded creative scope (owner, 2026-11-29)

### Professional Effects Engine (reuse, do not rebuild)
Verified in this environment (see `design/effects.json` once generated, and the catalog):
| Capability | Library (licence) | Status |
|---|---|---|
| Shader transitions | `@remotion/transitions` (Remotion licence, free for individuals): 22 presentations incl. crosswarp, film-burn, zoom-blur, cube, book-flip | HTML-in-canvas works in our headless Chrome |
| 339 more transitions | `gl-transitions` 3.4.0 (MIT/BSD per shader) through `makeHtmlInCanvasPresentation` adapter (`render/src/lab/FxLab.jsx: glPresentation`) | Adapter works; each shader batch-tested |
| ~89 GPU effects | `@remotion/effects`: LUT, curves, levels, color-correction, white-balance, glow, lens-blur, chromatic-aberration, light-leak, film-burn, halftone, duotone, noise/grain, vignette, shatter, displacement, corner-pin, sphere/cylinder, page-turn... | Works only with Chrome `gl=angle-egl` (default set in `render/scripts/chrome.mjs`) |
| Motion blur | `@remotion/motion-blur` (MIT): `<Trail>`, `<CameraMotionBlur>` | Installed; to wire into moves/transitions |
| 3D | `three` 0.187 (MIT) + `@remotion/three` (MIT) + `@react-three/fiber` | To add: 3D titles, camera moves, video-on-geometry |
| Speed ramps | Remotion `playbackRate` + own time-remap helper (source time = integral of speed) | To build |
| Grading | `@remotion/effects/lut` (inline .cube) + curves/levels; ffmpeg `lut3d` for the final pass | LUT library to curate (self-generated or CC) |
| Masks / mattes | CSS masks + MediaPipe selfie segmentation (text behind subject) | To build |
| Kinetic typography | Own engine on `@remotion/layout-utils` (measure/fit) + per-word/per-glyph animation | To build (Typography Engine) |
| Procedural texture | `@remotion/noise`, effects: paper, burlap, speckle, scanlines | Installed |
Order: (1) registry + catalog of what renders; (2) expose a curated subset as Director tools with "when to use"
notes; (3) motion blur + speed ramps; (4) kinetic type; (5) mattes; (6) 3D.

### Typography Engine
- Font library: 46 OFL families now (36 Hebrew). Israeli foundry sites (nd-design list) are blocked in this
  environment and their free licences do not grant server/AI use; see `design/FONT_LICENSING.md`. Next sources to
  add without purchase: Culmus (GPL+font exception), Open Siddur OFL pack, GitHub OFL releases by Israeli designers.
  Paid Israeli families stay a proposal list for the owner (needs purchase + written AI/server permission).
- Engine: hierarchy by scale/weight, balanced line breaks, Hebrew/Latin run isolation with matched x-height,
  optical sizes, tracking by size, numerals, punctuation hanging, per-word and per-glyph animation primitives,
  fit-to-box (layout-utils), contrast-aware colour against the measured background.

### Creative Intelligence
- **Capability cards**: every tool/effect/transition/font/language has a card (what it does, how it looks: catalog
  still or loop, when it works, when it is cheap, cost, parameters). The Director gets cards as text and, in the
  bake-off, as images (vision) so it knows how things look, not only their names.
- **Intensity dial per video** (0 calm/premium → 3 bold/showy), chosen by the Art Director from content + brief.
  Design languages define what each level allows; bold languages get richer transitions, kinetic type, speed ramps.
- **Anti-slop reframed as craft checks, not suppression**: rules target cheapness (inconsistency, unmotivated or
  default-looking effects, clutter, illegibility, mismatched fonts, overused presets), never ambition. A bold,
  dense edit passes if it is motivated (beat, stress, scene change), consistent and finished. Budgets scale with the
  intensity dial instead of being fixed.
- **Combination rules**: effects are composed from motifs (one transition family, one type-motion grammar, one
  texture) so bold edits stay coherent.
- Target: outputs that look like a professional editor spent hours on them.

## Quality metrics
See the artifact for the full table. Primary KPI: share of outputs the owner would publish as-is.
Automatic gates: 0 invented caption text, 100% Hebrew word order (OCR), 0 text-on-face frames, safe zones,
-14±1 LUFS, no unintended black frames, anti-slop rule violations = 0.
