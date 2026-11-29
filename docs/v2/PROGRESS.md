# Progress log (v2)

Newest first. Each entry: what changed, what was verified (and how), videos delivered, next steps, blockers.

## 2026-11-29 · session 1, part 3 (network, corpus, first end-to-end reel)

Done
- Environment `wa-editor` created (owner approved from the web app; the phone app's approval window failed).
  Added later: `us.aws.cdn.hf.co`, `cas-server.xethub.hf.co` (HF file CDN). Hugging Face read token saved as a
  network secret (proxy-injected; set `HF_TOKEN=proxy-injected` for libraries that insist on a variable).
- Anthropic API key **cannot** be stored as a network secret (Anthropic hosts excluded by the platform). The owner must
  add it as an environment variable in the environment settings; paid calls still need his spending approval.
- Models: ivrit-ai/whisper-large-v3-turbo-ct2 (Hebrew) and mobiuslabsgmbh/faster-whisper-large-v3-turbo (other
  languages), downloaded with `HF_HUB_DISABLE_XET=1`.
- Corpus (`editor/corpus/manifest.json`, data in `data/corpus/`, gitignored): 38C3 talks BEESAT + 3DS (CC BY 4.0,
  via ftp.fau.de mirror), Tears of Steel 720p (CC BY 3.0). **Hebrew Channel 2 clips (14, CC BY-SA 3.0) blocked by
  Wikimedia HTTP 429 (Retry-After 600)** from this environment; fetch.py now honours Retry-After; retry one at a time.
- Media index (`editor/index`): ASR words, shots, MediaPipe faces/people (now one sequential ffmpeg decode: 7x faster),
  loudness curve. Needs `apt-get install libegl1 libgles2` for MediaPipe.
- Design languages (4) + token resolver + anti-slop validator; Reel composition (track/fit reframe, karaoke variants,
  hook title); reel builder; heuristic moment miner (baseline); podcast runner `editor/podcast/run.py`
  (index → moments → timeline → slop check → render → two-pass loudnorm −14 LUFS → contact sheet).
- Measured on a 90 s excerpt (4 vCPU, loaded): ASR ~43 s, render of 36 s 1080x1920 ≈ 140-150 s (≈4x realtime).

Videos delivered
- `reel_v2_editorial-clean.mp4` (first end-to-end reel from real footage; −13.9 LUFS) and `framing_v1_vs_v2.jpg`
  (failure: v1 crop bled into the slide and left the speaker small).

Failures found and fixed
- 0.14 s caption crashed Remotion interpolate (validator had flagged it): builder now merges flash groups; renderer clamps.
- Crop bled into the slide panel / speaker too small: zoom from person width, face on upper third.

Known issues / next
- A thin slide strip still shows at the left edge on side-by-side talk layouts → detect the PiP panel bounds, or
  add a "stacked" layout (slide on top, speaker below) chosen by the art director.
- Hooks are verbatim first sentences (weak). Needs the LLM director (blocked on API key + spend approval).
- Full BEESAT index was running at the end of this part (data/index/en-38c3-beesat.json); then run the full podcast
  runner with 2-3 languages and deliver the set incl. failures.

## 2026-11-29 · session 1, part 2 (font library + visual catalog)

Done
- New Remotion project `render/` (Remotion 4.0.547, React 19.3.1, pinned). `render/scripts/chrome.mjs` finds the
  cloud Chrome automatically.
- Font library: 46 OFL families via npm `@fontsource/*` (36 Hebrew, 10 Latin). Facts (weights, scripts, licence)
  extracted from the installed packages → `design/fonts.verified.json`; art-direction curation (category, voice, role
  scores, caption/headline weights, pairings, slop risk, notes) in `design/build_fonts.py` → `design/fonts.json`.
- Licensing research incl. AlefAlefAlef AI clause → `design/FONT_LICENSING.md`. AAA free fonts excluded.
- Visual catalog rendered by the real renderer: `render/scripts/catalog.mjs` (46 cards in ~70 s) →
  `catalog/fonts/*.jpg`; `design/build_catalog_html.py` → `catalog/index.html` (filters by role/script/category/slop).
  Published privately: https://claude.ai/artifact/6x2cnTj8iPf4B1k8JETTui
- Bugs found and fixed while checking renders: English cards squeezed the caption box (flex shrink); catalog filter
  script had a syntax error (verified each filter with Playwright).

Next (art direction)
- Tokens + 3-4 design languages + anti-slop validator; caption-style and motion samples in the catalog (videos);
  render specimens over real footage once the corpus is downloaded.

## 2026-11-29 · session 1 (audit, plan, first fix)

Done
- Restored the repo from the owner's Drive bundle into GitHub `sa0527603879-sudo/wa-editor` (branches `master`,
  `exp/timeline-v3`). Backup branch `backup/master-20261129` = pre-fix production code.
- Independent audit (Hebrew report in chat). Key verified facts: 181 tests passed; live pipeline renders;
  Remotion experiment renders (10 s 720p in 36 s on 4 cores); exp breaks on a fresh install (OpenCV 5);
  animated-caption Hebrew word-order bug in the live bot.
- Plan approved in direction (docs/v2/PLAN.md, artifact link inside). Art Direction layer added (docs/v2/ART_DIRECTION.md).
- Caption bug fixed: ASS `Encoding -1` on all styles. Verified by OCR (3/3 Hebrew cases) and Chrome RTL reference
  (mixed Hebrew/English). New `tests/test_caption_bidi.py` fails 4/4 on old code, passes on fix. Suite: 185 passed.
  Draft PR #1 → `master`. **Not deployed** (needs owner approval and server access).
- Branch `v2` created from `exp/timeline-v3` + the fix.

Videos delivered
- `caption_fix_before_after.mp4`: live bot output on the synthetic sample, before vs after the fix.

Blockers / waiting on owner
- Network: the dedicated environment request (HF, Commons, CCC, FOSDEM, Blender, AMI, Pexels, fonts, Anthropic,
  Telegram) was interrupted; resend and get approval. Without it: no models (ASR) and no corpus downloads.
- Keys (secure form only): Hugging Face read token; Anthropic API key (no paid calls until the owner approves spend).
- Telegram test bot: token goes in the URL path, so the proxy cannot inject it. Plan: test against a local mock Bot API;
  real-bot tests happen on the server later.
- Pexels uses `Authorization: <key>` without "Bearer"; the secure form may not support that. Fallback: Commons/Blender B-roll.

Next
1. Get network + keys approved.
2. M0: corpus fetcher + licence manifest; eval harness; CI.
3. M1 slice: `render/` Remotion project with token-driven primitives; font library (OFL via npm @fontsource);
   Art Direction v1; visual catalog; minimal index; Director v1; local Telegram mock end-to-end.
