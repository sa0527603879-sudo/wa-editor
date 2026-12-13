# Progress log (v2)

Newest first. Each entry: what changed, what was verified (and how), videos delivered, next steps, blockers.

## 2026-12-13 · session 7 (publishing assistant: video + caption -> Instagram, YouTube, TikTok via Buffer)
**Owner request:** turn the Telegram bot into a personal assistant that posts his videos to Instagram, YouTube and
TikTok: he sends a video and the caption, the bot uploads everywhere. No paid services, no extra server.

**Decision: Buffer, not three developer apps.** His free Buffer plan has exactly 3 channels and a free API key.
Direct TikTok posting needs a TikTok audit; unaudited apps can only post SELF_ONLY from private accounts (TikTok
content sharing guidelines), and the audit targets apps for a wide audience. Buffer is already approved.

**What changed**
- `editor/publish/buffer.py`: GraphQL client (api.buffer.com), one tus upload (uploads.buffer.com, max 100 MB in one
  request), `createPost` per channel with `shareNow`, post status + external link. Per-network metadata: Instagram
  reel + shouldShareToFeed, YouTube short/regularVideo + title + categoryId 22, TikTok none.
- `editor/publish/flow.py`: bot flow. Video with caption -> preview (caption as written, YouTube title suggested by
  Haiku or the caption's first line, one toggle per connected network) -> "🚀 לפרסם" -> upload, post, follow status
  for up to 4 minutes, report a link per network. Video without caption -> the bot asks for it. Reply to the
  preview with new text = new caption; "כותרת: ..." = new YouTube title. Log in `data/bot/jobs/<ts>/publish.json`.
- `test_bot.py`: `u|<job>|...` buttons, caption/title text hook, video -> publish when `BUFFER_API_KEY` is set and
  the caption has no edit word ("תערוך", "פודקאסט", "אופנה", "סטודיו", ...). Without the key nothing changes.
- `tests/test_publish.py`: 8 tests, fake Buffer + fake Telegram, no network.

**Verified:** 8/8 tests pass (run with a stub HTTP module; the cloud session had no project venv). Not yet run
against the real Buffer API: no key and no connected channels on 2026-12-13.

**To go live (needs the owner):** connect Instagram (professional account), YouTube and TikTok in Buffer; create the
API key at publish.buffer.com/settings/api; add `BUFFER_API_KEY=` to the bot's env file on the server; deploy this
branch and restart `wa-v2-test`. Open: Buffer's exact single-request upload headers and post status values are taken
from the docs text, confirm on the first real post.

## 2026-12-07 · session 6 (studio engine wired into the Telegram test bot)
**What changed**
- `editor/bot/studio_route.py` (new): routing + studio run for the test bot. Podcast words or long/audio-only
  files keep the old podcast pipeline. Fashion words → fashion engine. Studio words, or any video ≤ 180 s
  (`WA_STUDIO_MAX_S`), → "decide": after the transcript index, < 40 words/min → fashion, else talking head.
  Non-Hebrew talking clips fall back to podcast. Sends the reel (rating keyboard, Hebrew QA caption), the
  12-frame QA sheet (`sendPhoto`) and a stage summary; registers the reel in feedback as `studio-<mode>`.
- `editor/engine/prepare.py` (new): separation → small masks → clean plate → studio plate, cached by
  `prepare.json`, and resumable: if `subject.webm`/`boxes.json`/plate npys exist, separation is skipped.
- `test_bot.py`: `Telegram.send_photo`, studio branch in `run_job` (before language detection for fashion,
  after the index for talking/decide), short-video start message (no "3 reels" note), /help lists 3 modes.
- `mock_telegram.py`: `MOCK_KIND=video` (sends a `video` with duration), saves sendPhoto as `photo{n}.png`.
- **Bug fixed: OpenCV cannot read/write non-ASCII paths on Windows** (`cv2.imread` → None, `cv2.imwrite`
  silently writes nothing). The project path contains "עורך טלגרם". `prepare.py` and `fx/studio.build_plates`
  now use PIL. This also explains the missing `plate_raw.png` of the overnight run. Do not use cv2 file I/O.

**Verified (mock Telegram on port 18431, `ANTHROPIC_API_KEY=` empty, cost $0)**
- `data/meta_test/raw.mp4` (76 s, no caption) → route talking (50 wpm) → 31 s reel, QA passed,
  −14.0 LUFS, peak −4.4 dBTP, 14 on-screen lines, 5 compositions, 8 fonts, 2 retakes removed, 4 SFX.
  Bot sent: start/progress messages, sendVideo with caption + 1-5 keyboard, sendPhoto (sheet), summary.
  Output: `data/bot_mock_studio/{video1.mp4, video1_phone.mp4, photo1.png, sent.jsonl}`.
- Timings on the owner's laptop (CPU): language 82 s, index 253 s, separation 657 s on the first run
  (≈ ×8.6 clip length; resumed run 41 s), edit + QA + render 19.1 min. Fresh end-to-end ≈ 36 min.
  Peak memory 4.2 GB. Tests: `tests/test_studio_route.py` + `tests/test_engine_rules.py` 18 passed.
- Mock recipe (Git Bash): `MOCK_KIND=video .venv/Scripts/python.exe -X utf8 -m editor.bot.mock_telegram 18431
  <video> "<caption>" <outdir> &` then `TELEGRAM_API_BASE=http://127.0.0.1:18431 WA_TEST_BOT_TOKEN=dummy
  ANTHROPIC_API_KEY= PYTHONUTF8=1 .venv/Scripts/python.exe -X utf8 -m editor.bot.test_bot`.

**Next**
- Render is the slowest stage (19 min for 31 s): profile Remotion concurrency / WebP sequence size.
- The podcast path's analysis estimate ("כ-1 דקות") is far off on the laptop (253 s); recalibrate.
- Fashion route through the bot not yet run end-to-end with a real clip (engine verified in session 5).
- Deploying to the live bot (master / Contabo) needs the owner's approval.

## 2026-12-07 · session 5 (overnight autonomous run: asset masters, FX pack, studio engine + QA loop)

Owner brief (overnight, until 10:00): build and test the editing engine and its assets. Iron rules: real
royalty-free music only (no synthesis); no denoiser on speech; -14 LUFS, true peak < -1.2 dBTP; big text always
readable (above the head or in side space, never behind the face); talking clips break the uniform template (fonts,
sizes, compositions and subject position change between beats); no-speech fashion/visual clips carry zero text by
default; auto-SFX placed at cut_ms - peak_ms on 30-40% of main transitions. Owner note: the focus is regular and
"crazy" reels, not podcasts (keep the podcast infrastructure anyway).

Stage 1 - MUSIC_MASTER (commit abf54e8): `scripts/assets/` collector + analyser (BPM, beat grid, downbeats, drops,
loudness) over the owner's local Mixkit music, sorted into mood folders (01_Luxury_Fashion_Runway ...
05_Talking_Head_Clean_Bed). Drive: MUSIC_MASTER folder 1I22uHnCCSSIG1-tSiXfDN53MrtYbMzCe. Four tracks over the
connector's ~7 MB upload limit are still local only (mixkit_623, 188, 565, 605; ~9 MB each) - upload by hand.

Stage 2 - FONTS_MASTER (commit abf54e8 + this session): 151 fonts (Display 33, Serif 46, Bold 56, Hand 16), each
glyph-checked for full Hebrew + punctuation, classified, with specimens. Variable Google fonts are instanced to static
weights (`scripts/assets/font_instances.py`); the owner's personal fonts get licence detection (OFL / GPL+FE /
unverified) in `fonts_master.py --personal`; novelty families (keyboard, initials, icons, braille, dingbats) are
rejected. The owner's BeSimcha fonts are OFL but miss "%" so they are excluded. Old catalog kept as
FONTS_MASTER_prev_20261207 on the Desktop. Drive: FONTS_MASTER folder 1CpMeEOPHAbHqtgVzYGYeTUAdK5VoHC5f (catalog
json, specimens zip, one zip per class split into <= 5 MB parts).

Stage 3 - FX pack (commit e9f8a6a): `editor/fx/` subject separation (MediaPipe matte, clean plate, rim light,
edge decontamination), speed ramps, whip pan + chroma split, real Mixkit light leaks as screen-blended overlays,
4 grade presets (`design/fx/grades.json`). Renderer: `render/src/Studio.jsx` composition.

Stage 4 - studio engine (`editor/engine/`):
- `talking_head.py` (Talking-Head Pro): retake removal (keeps the last take), dead-air tightening, chunking at
  punctuation / pauses > 0.32 s / max 6 words, occupancy-grid layout from the subject masks (free rectangle in the
  composition zone, fitted with the real font file, min 64 px). Compositions side_left / side_right / above /
  depth_top / close rotate per beat with different font casts; the subject is moved and zoomed per composition;
  hard cuts (whip + whoosh) on ~1/3 of composition changes; light leak, film burn on the last beat; music from
  MUSIC_MASTER 05_Talking_Head_Clean_Bed starting on a downbeat, ducked under the voice.
- `fashion.py` (Luxury Visual): cut grid from the track's beat grid (one shot per bar before the drop, every two
  beats after), speed ramp into the drop, flash + chroma on the drop, whips, riser/whoosh/impact SFX, zero text.
- `mix.py`: voice (highpass only, no denoise) + ducked music + peak-aligned SFX, two-pass loudnorm -14 / -1.5 +
  limiter; music-only mode for fashion. `qa_studio.py`: pre-render (geometry: text never touches the subject mask;
  glyph coverage; logical word order; sound rules) and post-render (loudness, 12-frame sheet, halo/fringe score on
  the subject frames, frame fidelity of the rendered subject sequence). `run.py` loops up to 3 fix iterations.
- Tests: `tests/test_engine_rules.py` (12) encode the iron rules.

QA loop on META_REEL_TEST (genuine iterations, each found by looking at frames):
1. out_th: passed the first checks (I -14.0, TP -4.4).
2. out_th2: heavier fonts after visual review; then a white glow around fast hands was seen at 5.3 s -> new halo
   metric (fails out_th2 at 2.06) -> matte fixes in `editor/fx/subject.py` (rim only inside the solid subject,
   stronger decontamination, alpha choke, bright-fringe suppression).
3. out_th3: halo still flagged (2.28); looking at the frame showed grey 16x16 squares on the body. Cause:
   ffmpeg's libwebp encoder runs "conditional replenishment" on yuva420p image sequences and rewrites unchanged
   blocks with stale data. Fix: export the subject frames as bgra (same size, 0 bad px); new QA gate
   `seq_fidelity` compares the rendered frames with the matte video (fails out_th3 at 856 px).
4. out_th4: PASSED. I -14.0 LUFS, TP -4.4 dBTP, pre-render checks clean on the first iteration, seq_fidelity 0 bad
   px, 12-frame sheet reviewed: Hebrew in the right order, no tofu, text never over the head, no white halo around
   the hands (A/B crops at 5.3 s against out_th2), 5 compositions and font changes between beats, subject moves.
   Delivered: `data/meta_test/out_th4/reel.mp4` (+ `reel_phone.mp4`, crf 21, 18 MB) and `qa_sheet.png`.
   Blocker documented: no automatic halo metric found. The fringe score is driven by the white shirt collar and
   does not separate out_th2 (visible glow) from out_th4 (clean); five variants were tried (outer edge band, alpha
   band, visible brightness, outer ring, plate-colour contamination). It is now advisory in qa.json; the halo gate
   is the sheet + full-res frames by eye.

Fashion (Luxury Visual) demo: `data/fashion_test/out2/reel.mp4` - Cat Walk (Mixkit, 129 BPM), 14.9 s, 12 shots
from local Mixkit abstract/bokeh/dancer/ink/city footage, speed ramp into the drop at 7.38 s, flash + chroma on
the drop, 2 real light-leak overlays, 4 SFX (share 0.36), 0 text, every cut on a beat; I -13.9, TP -1.6. First two
renders failed with Remotion "No frame found at position" (stock file, then the ramp file). Fix: every shot and
overlay is cut to the used piece and re-encoded at constant 30 fps, GOP 15, no B-frames (`fashion._normalize`,
`speed_ramp.render -bf 0`). The third render still failed at random on a normalised shot, so fashion shots are now
rendered like the subject: a bgra WebP sequence per shot through <Img> (`fashion._to_seq`). Visual review of out2
found a near-black night-city shot; new dark-shot guard (`DARK_YHIGH` = 40 on the mean 90th-percentile luma; the
city clip scores 30.6, the dancer-in-the-dark clip 49.6 and stays). out3 = final fashion demo: passed, I -13.8,
TP -1.6, the dark clip rejected and listed in `timeline.rejected_dark`. Delivered out2 and out3.

Windows notes: Remotion 4.0.547 OffthreadVideo fails on alpha VP9 ("No frame found at position") at random
frames, so the subject is pre-cut into output order and rendered as a WebP sequence through <Img>. Pre-existing test
failures on Windows (not from this work): fcntl, libraqm missing, charmap decode, network tests.

Open / next
- Fashion mode was tested on Mixkit abstract/bokeh/dancer footage only; real runway footage from the owner needed.
- Upload the 4 large MUSIC_MASTER tracks to Drive by hand (connector limit ~7 MB; Chrome upload needs the OS file
  picker). Demo videos are also over the limit: they stay in `data/` and were sent in chat.
- A reliable automatic halo metric (idea: compare edge colour with the clean plate after aligning to the reframed
  subject, or a small learned classifier on labelled crops from out_th2 vs out_th4).
- Fashion: per-shot exposure match between neighbouring shots.

## 2026-12-03 · session 4 (stage 2 "real in-reel editing", part 1)

Done (code)
- `editor/reel/tighten.py`: cuts dead air inside each reel. Silences come from the audio (10 ms energy, threshold
  max(floor + 12 dB, loud speech - 35 dB)), not from ASR gaps: ivrit-ai Whisper writes no fillers ("אממ" = 0 of 1641
  words in the 15-min test) and smears word ends into pauses. A pause longer than the language's `max_gap` keeps
  `keep_gap` of silence; filler words the ASR did write are removed too. Cuts sit on the 30 fps grid. Pace comes from
  the language (`edit` block) or its intensity: calm 0.70/0.34 s, editorial 0.45/0.20, cinematic 0.60/0.28,
  viral 0.26/0.10. `tighten=False` keeps the old single-take clock.
- `editor/reel/build.py`: both builders follow the cut. A shot's framing is split over the kept pieces; the slow
  push continues across a cut (keys shifted); every jump cut inside one shot flips the framing between 1x and
  `cut_zoom` (1.05-1.14 by intensity) so it reads as an intentional punch. Captions, emphasis, punch-ins and impact
  fx are retimed to the output clock. Caption groups broken by the line budget never end on a leaning word
  ("של", "the"). 2-frame audio ramps on every cut edge.
- `editor/reel/qa.py`: gates after every reel - timeline (captions inside the reel, no overlaps, reading speed for
  static captions, no holes/overlaps between pieces) and file (duration, loudness, true peak, dead air left in,
  clicks at cut points, black and frozen picture). The bot writes the result in Hebrew under each reel and in job.json.
- `editor/sound/sfx.py`: sound effects by the owner's SOUND-RULES.md (voice first, a reason on screen for every
  effect, never on captions/labels/plain jump cuts, no sound twice in a row, peak one frame after the picture,
  >= 10% energy in 500-8000 Hz for phone speakers, 4-8 dB under the voice). Events: hook title (whoosh), layout
  change (whoosh), punch-in (soft hit, loud languages only), cinematic opening (swell, once). Library = the owner's
  local Mixkit folder (`WA_SFX_DIR`); the files are never copied into git (Mixkit forbids redistribution; it is also
  not one of the repo's standard licences, so the owner was asked to confirm). `WA_SFX=0` turns effects off.
- Renderer: `zoom_mul`, per-piece volume ramps, multi-segment podcast audio, `tl.sfx`; `public.mjs` links sfx files.

Verified
- Unit tests `tests/test_stage2_edit.py` (11). Whole suite: 166 passed; the same 9 v1 failures + 6 fcntl errors.
- Mock bot end-to-end (3 min Hebrew audio, Claude plan, approve, rate, comment): 2 reels, 0 failures, 7.4 min,
  $0.015. Reel 1: 3.8 s of pauses cut (10 cuts); reel 2: 2.4 s (5 cuts). QA passed on both.
  First run failed: sfx files were not linked into the render bundle (fixed in public.mjs).
- Video (English talk, 5 min cut of 38c3 BEESAT, CC BY 4.0): viral-bold 33.6 s -> 28.4 s (8 cuts, punch framing
  on jump cuts, 2 emphasis punch-ins, 4 effects: title, layout change, 2 punches); editorial-clean -> 29.8 s (5 cuts,
  title + layout whoosh). Render 2.1-2.4 min per reel on the laptop (concurrency 8), QA passes on both.
- Failure found by looking at frames (QA had passed): the first 10 s of every version showed a dark empty crop.
  Cause (pre-stage-2): the talk dissolves from camera to full-screen slides, AdaptiveDetector saw one 4-minute shot,
  and the crop tracked the speaker's position over a slide. Fixes: `_presence_cuts` splits a shot where a person
  appears/disappears for >= 1.5 s (slides now use `fit`); new QA gate `empty-picture` (>= 65% flat tiles for 1.5 s);
  QA `pieces-gap` now also catches a hole at the start (the cut's lead-in started 4 frames before the first shot).
- Delivered to the owner: viral before/after, editorial after, Hebrew podcast reel from the mock bot run.

Known issues / next
- A full-screen slide in a 9:16 reel is small and the hook title can overlap it (`fit` placement, pre-existing).
- Music: no licensed music library on disk; the renderer supports `tl.music` but nothing is placed. Owner decision
  needed on the source (and on keeping Mixkit SFX).
- Next in stage 2: music bed with ducking under speech, B-roll/visual inserts, caption rules learned from comments
  (size, position), punch-ins chosen by Claude on meaning instead of the word heuristic.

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
