# Render performance investigation — ChatGPT continuation (2026-11-29)

Base: v2 at 65c43de. Isolated branch, no production changes, no paid calls.

## Findings from code inspection (not measured)
- Reel.jsx routes the whole picture through HtmlInCanvas whenever look is enabled. The static grade, vignette and grain run throughout the reel; timed impact effects are active for only a small fraction. Luxury has no timed effects but still uses the chain. This is a candidate bottleneck, not proof.
- render.mjs used all reported CPUs. That can oversubscribe constrained containers. It now defaults to availableParallelism and supports RENDER_CONCURRENCY.
- The old render_all.sh contains session-specific absolute paths. Use the portable benchmark below to reproduce the raw renders.

## Reproduction
From repository root, after npm ci in render/, with the original BEESAT source available as data/corpus/en-38c3-beesat.mp4:
```bash
python3 experiments/2026-11-29/benchmark_render.py --public-dir data/corpus --out /tmp/wa-bench-c2 --styles luxury-minimal --variants original no-picture-fx --frames 0-59 --concurrency 2
python3 experiments/2026-11-29/benchmark_render.py --public-dir data/corpus --out /tmp/wa-bench-c1 --styles luxury-minimal --variants original no-picture-fx --frames 0-59 --concurrency 1
python3 experiments/2026-11-29/benchmark_render.py --public-dir data/corpus --out /tmp/wa-bench-all --concurrency 2
```
Use separate output directories. Inspect benchmark.json and per-run logs (bundle and render timings are logged separately by render.mjs). The full runs output raw MP4s; apply editor.podcast.run.master and sheet afterwards. no-picture-fx disables picture effects only; it is a diagnostic, not a publishable replacement. Compare visuals and time at 1080p and 540p; test both quiet and impact-heavy time ranges. A timeout is a failed measurement, never a successful render. Chromium descendants may survive a timeout; inspect/stop them before repeating in the same environment.

## Optimization decision after measurement
If the effect chain dominates, prototype a picture-only prepass with FFmpeg for supported static look parameters, keeping captions/titles out of grading. Preserve reference frames and compare visually; do not assume FFmpeg grade semantics equal Remotion's. Keep the exact rendering path as fallback. Avoid paying for a GPU until measured.

## Verification
Local Python compilation and a mock node orchestration test passed: original and no-picture-fx jobs produced distinct timelines and reports. Mock files were not actual video. Real Remotion rendering was NOT run here: container cannot resolve github.com, no downloaded BEESAT source or installed project dependencies. No measured speedup or completed three-style outputs claimed.
