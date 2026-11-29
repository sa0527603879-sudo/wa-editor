# Semantic motion graphics — v0 (2026-11-29)

This is an initial safe creative assembly interface, not a general arbitrary-code generator or an AI Director. The Director can eventually propose new combinations of shapes, typography and timing as JSON. No new dependencies, network access, eval, arbitrary CSS, scripts, shader code or asset paths are exposed through this schema.

## Timeline interface

Optional `motion` array (max 8 cutaways, 1–12 seconds each, max 32 layers each). Scenes use absolute timeline seconds; layer start/end are seconds relative to the scene. Scenes must be chronological, nonoverlapping and may not overlap title cards. Each scene requires id, purpose, evidence (source excerpt/reason, not displayed), background (ground/dark), and layers. Evidence is required metadata, not a verified claim; a future Director/critic must cross-check it against the transcript. Graphic labels are not dialogue captions. No fabricated dialogue.

Each layer: kind (text/rect/circle/line), normalized x/y/w/h in the central safe canvas, start/end, enter (none/fade/rise/pop), color (text/accent/muted); optional opacity and shape outline. Text additionally requires text (max 90 chars), size (fraction of composition width), role (title/caption/label), align (start/center/end). React renders text literally; tokens supply typography/colors. Animation depends only on frame, not real time. Cutaways cover the picture and lower third but keep audio and captions; original timelines are unchanged. Test text fit, contrast, caption interactions and RTL in the actual renderer; validation alone does not establish aesthetics. Circle layers may appear elliptical if the box aspect ratio differs.

## Verification and next steps

- `cd render && node tests/motion-spec.test.mjs` — 22 pure validation/pose checks. The exact test functions were executed in the development JS runtime before commit. No Remotion installation or render was available in this session, so JSX integration, audio preservation, visual quality and render cost are NOT yet verified.
- `experiments/2026-11-29/motion-demo.json` is a synthetic example, not an output from an LLM or real footage. Merge its motion array into a compatible >=9s Hebrew test timeline with no overlapping titles; do not attach unrelated labels to speech. Render via existing render.mjs.
- Next: render a real Hebrew and English example, verify audio and captions and compare performance, use Onda components through narrow adapters, build structured Director tool output, verify evidence/avoid caption collisions, collect previews, and only then consider a separate isolated custom-code worker with no secrets/network and a review gate. Do not execute model-written code inside the renderer.
