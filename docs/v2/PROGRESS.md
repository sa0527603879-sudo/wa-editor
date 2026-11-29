# Progress log (v2)

Newest first. Each entry: what changed, what was verified (and how), videos delivered, next steps, blockers.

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
