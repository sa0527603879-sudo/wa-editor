# Progress log (v2)

Newest first. Each entry: what changed, what was verified (and how), videos delivered, next steps, blockers.

## 2026-11-30 · session 3b (stage 1 "the brain": first real Claude runs)

Owner direction: the bot is "dumb"; long-term goal is a multi-cam TV-production editor in Telegram (research summary
and 5-stage plan agreed in chat: 1 brain, 2 real in-reel editing, 3 long-form, 4 multi-cam, 5 move to Contabo).
Owner answers: footage = podcasts/interviews + events/weddings + social content; compute = keep the Contabo VPS
(4 vCPU / 8 GB, no GPU; owner decided to keep it, never cancelled); he will shoot multi-cam test footage himself.
Claude promo credit: $97.97 left, expires 2026-12-14 (checked in the console).

Done (code)
- `editor/bot/understand.py`: free-text Hebrew messages -> structured request (n, style, length, focus, avoid) or a
  question answered in Hebrew (Haiku 5.5, ~$0.0002 per message; regex fallback without key or on error).
- Plan approval: before rendering, the bot sends the plan (moments, why, hook, style) with buttons approve / change;
  a change request re-runs Claude with the owner's words (max 4 rounds; 30 min without answer -> proceeds).
- `editor/feedback/rules.py`: after each comment Claude (Sonnet) rewrites up to 12 standing rules from all feedback;
  rules go into every moments prompt; `/feedback` lists them with delete buttons; deleted rules are never re-learned.
- LLM ledger: per-call reservations with 15-min expiry (a reservation leaked when a call died mid-way).
- `editor/env.py` never loads the real .env under pytest (a test had made one real $0.0002 call before this fix).
- Language-ID model cached per bot run (was reloaded every job, ~57 s). Mock Telegram: `MOCK_PLAN="ok"|"edit|<text>"`,
  `WA_FEEDBACK_DIR` keeps mock feedback out of the owner's real profile.
- Tests: `tests/test_stage1_brain.py` (understand, plan flow, rules, ledger expiry).

Verified
- Mock end-to-end with real Claude (3 min Hebrew audio): understood "מספרים מפתיעים" as focus; plan -> change request
  -> new plan -> approve -> render -> rating 3 + comment -> 2 rules learned. 8.9 min total, $0.024, 0 failures.
- Bake-off round 1 (15 min of osim-history EP137, 6 clips per miner, blind Opus judge, /20):
  heuristic 10.8 (1 publishable) · Haiku 14.7 (3, $0.002) · Sonnet 14.2 (2, $0.041) · Opus 14.5 (2, $0.073);
  judge $0.065. Every Claude model beats the rules clearly; between models the gap is within noise on one episode.
  Heuristic failures: openings like "the second reason…", "the reason for this is…", garbled fragments.
  Output: `data/e2e/bakeoff_round1.json` (not in git). Spend today: $0.22.

Next
1. Bake-off round 2 on a different genre (geekonomy-656) before changing the default model (now Sonnet 5.5).
2. Stage 2: real in-reel editing (tighten pauses/fillers, punch-ins, music bed + ducking, SFX by SOUND-RULES,
   caption rules applied as builder knobs, automatic QA gates from ad-video-studio/motion-studio).

## 2026-11-30 · session 3 (owner's Windows computer, learning loop)

Context: development moved to the owner's own Windows 11 computer (Claude Code desktop, repo cloned to
`C:\Users\sa052\עורך טלגרם\wa-editor`). Python is `python` (3.12), never `python3`; local venv `.venv/` (git-ignored).

Done (code)
- Learning loop (`editor/feedback/store.py`): every reel the bot sends is registered (`data/feedback/sent.jsonl`) and
  gets inline 1-5 rating buttons; after a tap the bot asks for a free comment ('דלג' skips); a text reply to a reel
  also counts (optional leading "4" or "4/5"). Events in `data/feedback/feedback.jsonl` (append-only, crash-tolerant).
  Fed back: `as_prompt()` -> appended to the Claude moments/hooks system prompt together with the owner's request text
  (`moments_llm.mine(feedback=, request=)`; without them the prompt is byte-identical, so bake-offs stay comparable);
  `best_style()` -> default design language when the request names none (>= 2 votes, mean >= 3); `/feedback` command
  shows what was learned. Not yet: slop/craft rules from comments (needs an LLM distillation step).
- Windows support: `editor/llm/client.py` lock via msvcrt on Windows (fcntl elsewhere); ledger is now monthly
  (`data/llm/ledger-YYYY-MM.json`) to match the owner's $100/month frame. `render/scripts/chrome.mjs` uses
  `gl=angle` on Windows (EGL is Linux-only). UTF-8 everywhere the bot writes files; `run_bot.ps1` runs with `-X utf8`.
- `editor/env.py` loads the git-ignored `.env` (does not override real env vars). `.env.example` has the v2 keys.
- Mock Telegram: `MOCK_FEEDBACK="4|comment"` simulates the owner tapping a rating and writing a comment after each video.
- Tests: `tests/test_feedback_loop.py` (store, bot handlers, prompt injection, ledger lock on this OS).
  Suite on Windows: 145 passed, 3 skipped; 9 v1 (`app/`) tests fail and 6 cannot be collected because `app/` imports
  `fcntl` (Linux-only). Verified pre-existing: same failures with this session's changes stashed. Not touched (production).
- `editor/corpus/extract_arrow.py`: pulls the episode mp3 out of a downloaded HebDB .arrow shard (fetch did not).

Verified end-to-end on the owner's computer (mock Telegram, `MOCK_FEEDBACK="4|<comment>"`, no LLM key yet)
- 3 min of osim-history EP137 (min 10-13) -> 1 reel, 28 s, 1080x1920, editorial-clean: total 10.3 min (language +
  ASR/index 4.7 min, render 4.5 min with `gl=angle`), peak RAM 4.9 GB, mean CPU 77%, $0, 0 failures.
- Frames inspected: picture renders (no white frames), glow/vignette visible, Hebrew RTL correct.
- Rating tap -> "4/5 saved" -> comment -> stored -> `as_prompt()` contains it. Mock feedback was deleted afterwards
  so it does not bias the owner's real taste profile.
- Video delivered: `data/e2e/run1/video1.mp4` (not in git). Weak points (known): hook is the verbatim first sentence
  (no LLM), audio-only plate look is plain.

Next
1. Owner: fill `.env` (WA_TEST_BOT_TOKEN, ANTHROPIC_API_KEY), stop the Contabo test-bot poller, run `run_bot.ps1`,
   send real episodes and rate every reel. Check Anthropic credit balance/expiry (console -> Billing).
2. With the key: bake-off round 1 (moments + hooks, heuristic vs Haiku/Sonnet/Opus 5.5), then wire the Director.
3. Learning loop v2: distil comments into craft rules (slop checks + builder knobs such as caption size, ending padding)
   with a cheap Claude call; show the owner the rules it learned so he can veto them.

## 2026-11-29 · ChatGPT continuation (isolated feature branch)
- Added portable render benchmark and configurable concurrency; real render still blocked by missing runtime/media.
- Added bounded declarative semantic motion cutaways, renderer integration, CLI validation and synthetic demo. 22 pure JS checks passed; no actual video rendered here. See docs/v2/SEMANTIC_MOTION.md and RENDER_BENCHMARK.md. No paid calls, no production changes.
- Next: benchmark real effects, render motion demo and verify captions/audio/RTL, wire Director only after visual proof. No arbitrary code execution.


## 2026-11-29 · session 2 (creative proof: engine v3, three styles, capability catalog, onda)

Owner direction: stay on Remotion and integrate existing projects; move from research to creative proof:
a Director-searchable effects catalog by meaning/style/intensity/fit, best library components in the general
toolbox, and one raw moment edited in three styles (luxury-minimal, viral-bold, cinematic) by the general engine
only. Podcast-to-reels continues in parallel. Quality over quantity.

Done (code)
- Reel.jsx v3: picture layer inside one `HtmlInCanvas` effect chain from `@remotion/effects` (colour correction,
  zoom blur and chromatic impacts, light leak, film burn, vignette, animated grain); captions: phrase,
  karaoke, word-pop (spring per word, emphasis in accent or italic); titles: underline, box (tilted accent block),
  card (chapter card with dimmed picture and hairlines), whisper (tracked label + light serif); lower third,
  progress bar, letterbox; multi-panel clips.
- Builder: emphasis-word scoring (numbers, long content words, pauses), punch-ins limited by the language's zoom
  budget, drift/push keys, layouts: track (panel-aware crop), framed portrait (luxury: small speaker as a card
  with margins, no upscaling blur), stacked (cinematic: detected screen panel on top, speaker below, inside bars).
- Languages added: luxury-minimal (intensity 0), cinematic (2), viral-bold (3). Tokens carry look/fx/title/layout/ui.
- Slop rule fixed to count families the viewer actually sees (Hebrew main + Latin partner).
- Capability cards `design/capabilities.json` (53 cards: 29 in-engine, 18 verified, 6 planned) with
  `search(feel, intensity, content)` and `as_prompt()`; page builder `design/build_capabilities_html.py`.
- onda vendored to `render/src/vendor/onda` (MIT, commit 3c81405, see VENDORED.md); props go through each
  component's zod schema. 7/8 sample components render with Hebrew (chapter-card fails validation; most are sized
  for landscape and need size roles for 9:16).

Known issues found while art-directing previews (fixed unless noted)
- Luxury crop showed the slide edge and panel borders → framed-portrait layout + crop limits from the detected panel.
- Cinematic chapter card sat on the speaker's face → card dims the picture.
- Content-panel detector merged the slide with the dark background below → open/close morphology fix.
- Remotion bundler does not follow symlinks into public/ → hard links.
- Hooks are still verbatim first sentences (needs the LLM). Open: framed portrait crops the hair slightly.
- Render time with the GPU effect chain on this CPU-only box is high (measuring).

## 2026-11-29 · session 1, part 4 (effects engine proof, Hebrew podcast reel, Open Source First)

Owner decisions in this part
- Budget: up to $20 from the existing Claude API credit; first round ≤ $5. **Blocked: ANTHROPIC_API_KEY is not in
  the environment** (cannot be a network secret; the owner must add it as an environment variable; a new session
  picks it up). Harness is ready: `editor/llm/client.py` (hard cap, ledger in data/llm), `editor/podcast/moments_llm.py`,
  `editor/evals/bakeoff_moments.py` (heuristic vs Haiku/Sonnet/Opus 5.5, blind Opus judge).
- Strategy is now **Open Source First**: reuse the best existing projects; research + comparison only for now, do not
  replace the current system before a real proof of capability. Two research agents were launched (frameworks/full
  projects incl. HyperFrames and onda; models for vision/audio/sound design). Their reports must be turned into
  `docs/v2/OPEN_SOURCE.md` and a Hebrew summary for the owner.
- Roadmap extended: Professional Effects Engine, Typography Engine, Creative Intelligence (docs/v2/PLAN.md);
  anti-slop reframed as craft checks with an intensity dial (docs/v2/ART_DIRECTION.md).

Done
- Effects proof in OUR renderer (all on a real frame with a Hebrew caption):
  `@remotion/effects` 82/89 render (7 only need required params); `gl-transitions` 331/339 render through
  `glPresentation()` adapter (render/src/lab/FxLab.jsx); Remotion shader presentations work.
  **Requires Chrome `gl=angle-egl`** (default in render/scripts/chrome.mjs; "angle"/"swangle" give white frames).
  Registry: `design/effects.json` (status per item + art-direction notes for 42 curated effects);
  contact sheets: `catalog/effects/*.jpg`. Rebuild: `node scripts/gen-fx.mjs`, `node scripts/lab-batch.mjs ...`,
  `python3 design/build_effects.py <lab_dir>`.
- Hebrew: Wikimedia file host still returns 429 for this egress (even single requests). Hebrew test material now
  comes from HebDB on Hugging Face (CC BY 4.0 dataset; podcast rights are third-party → **internal testing only**):
  `he-osim-history-ep137-uboats.mp3`, `he-geekonomy-656.mp3`. ivrit-ai turbo ASR on 6 min: mean word p 0.959,
  ~1.9x realtime on loaded 4 vCPU.
- Audio-only podcast reels: `build_audio()` + `Plate` in Reel.jsx (typography is the picture; words light up).
- Media index: per-stage caching (resume), audio-only sources.

Videos delivered
- `he_reel_v2_typographic.mp4` (Hebrew, osim-history) and `he_reel_documentary-serif.mp4` (failure example: small,
  boring subtitle-on-black look).

Open Source First research: DONE → docs/v2/OPEN_SOURCE.md (decision: keep Remotion + libraries; HyperFrames tested
hands-on: Hebrew OK, ~1.8x faster on a text-only scene; proofs still owed are listed in §5 there).

Next
1. OPEN_SOURCE.md §5 proofs (full-reel Remotion vs HyperFrames; vet Remocn/onda/RemotionUI; matte; parallax; CLAP).
2. When the API key is present: run bake-off round 1 (cap $5), report table + examples.
3. BEESAT full index (data/index/en-38c3-beesat.json, resumable) → run editor/podcast/run.py in 2-3 languages.
4. Wire a curated effect subset + transitions into Reel.jsx as Director tools (intensity dial); motion blur; speed ramps.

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
