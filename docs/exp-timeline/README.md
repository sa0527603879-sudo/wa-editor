# Experiment: Timeline v3 (branch exp/timeline-v3)

Goal (Stage 0): prove that a structured, layered, keyframed Timeline JSON rendered by Remotion + ffmpeg can reach
a human-editor look on one real clip, then drive the same renderer from an AI Director. Nothing here touches the
live bot (app/), its service, or ANIM_BOT_ENABLED. Roll back: `git checkout master` (or delete the branch) and `rm -rf /opt/exp-editor`.

## Components
| Path | What | Status |
|---|---|---|
| exp/remotion/src/Timeline.jsx | Renderer: video, collage, text (animated RTL words), shape, color, image layers; per-layer keyframes (x, y, scale, rotate, opacity, blur), masks (star, circle, slash, wipe, bars), grade filter, vignette, audio tracks with volume keyframes | verified: renders, pixel-checked first frames |
| exp/remotion/src/kf.js | Keyframe interpolation (linear/in/out/inout/back) | verified |
| exp/remotion/render.mjs | CLI: timeline.json -> mp4, prints bundle/render seconds | verified |
| exp/manual/build_manual.py | Hand-authored timeline for tg-38 (no AI) = engine proof | verified |
| exp/manual/tg38_asr.json | whisper-ivrit word timings of tg-38 (existing ASR) | verified |
| exp/director/* | AI chain (Gemini analysis, Claude Director, critic) | NOT STARTED: waits for user approval of caps |

## Decisions
1. Renderer = Remotion (React/CSS compositing in headless Chrome) + ffmpeg for pre/post. Reason: masks, animated Hebrew
   typography, collages and keyframes are data in React; the same in ffmpeg filter_complex is brittle. Remotion Free License
   covers an individual (remotion.dev/docs/license/pricing, terms apply).
2. The AI only emits Timeline JSON; it never writes code. Effects come from a fixed, tested catalogue.
3. Server install is isolated: portable Node in /opt/exp-editor/node, no apt, no system changes.
4. Speech audio comes from one dedicated audio track; video layers are muted, so camera cuts never cut speech.
5. Beat grid from librosa (mixkit-music-109: ~70 BPM, beats every ~0.86 s).

## Known gaps (stage 0)
Grade is CSS filter only (no LUT yet). No stabilisation. No real multi-angle test (only one real clip exists).
Fonts: Rubik only. Transitions are mask/flash based, no shatter or WebGL transitions yet.
