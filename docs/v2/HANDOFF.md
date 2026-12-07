# Handoff for the next development agent (2026-11-29, end of session 2)

Read in this order: `CLAUDE.md` → this file → `docs/v2/PROGRESS.md` → `docs/v2/PLAN.md` → `docs/v2/ART_DIRECTION.md`
→ `docs/v2/OPEN_SOURCE.md`. Answer the owner (Shlomo) in Hebrew. No keys or secrets in the repo, ever.

## LATEST (2026-12-07, session 6) - studio engine is wired into the test bot: read PROGRESS.md "session 6"
- Short video (≤ 180 s) to the test bot → one studio reel (talking head, or fashion if < 40 wpm); "אופנה"
  forces fashion, "פודקאסט" or a long file keeps the podcast pipeline. Routing: `editor/bot/studio_route.py`.
- Never use `cv2.imread/imwrite` for files: they fail on the Hebrew project path. Use PIL.
- Mock end-to-end recipe is in PROGRESS session 6 (port 18431; 8765 is taken on this machine).

## Before that (2026-12-07, session 5, overnight autonomous run) - read PROGRESS.md "session 5"
- Asset masters on the Desktop (`עריכת סרטונים/MUSIC_MASTER`, `FONTS_MASTER`) and on Drive (MUSIC_MASTER
  1I22uHnCCSSIG1-tSiXfDN53MrtYbMzCe, FONTS_MASTER 1CpMeEOPHAbHqtgVzYGYeTUAdK5VoHC5f). 4 large tracks not on Drive yet.
- New studio engine `editor/engine/` (talking_head, fashion, mix, qa_studio, run) + FX pack `editor/fx/` +
  `render/src/Studio.jsx`. Run: `.venv/Scripts/python.exe -m editor.engine.run talking|fashion --src ... --out ...`
  (see run.py for flags). Iron-rule tests: `tests/test_engine_rules.py`.
- Remotion on Windows: alpha subject = WebP sequence exported as bgra (never yuva420p: libwebp conditional
  replenishment corrupts 16x16 blocks); every video input normalised to CFR 30, GOP 15, no B-frames.
- Halo QA is advisory (no reliable metric yet); review the sheet by eye. Real runway footage needed from the owner.

## Before that (2026-12-03, session 4) - stage 2 part 1 done: read PROGRESS.md "session 4"
- New: `editor/reel/tighten.py` (dead air cut by audio energy), jump-cut punch framing in `build.py`,
  `editor/reel/qa.py` (gates after every reel, Hebrew result under each reel), `editor/sound/sfx.py` (effects by the
  owner's SOUND-RULES.md, from his local Mixkit folder; never commit those files). Open: music source + Mixkit OK.

## Before that (2026-11-30 evening, session 3b) - read PROGRESS.md "session 3b"
- Goal now: multi-cam TV-production editor in Telegram. Agreed 5-stage plan: 1 brain (DONE: understand.py, plan
  approval, rules.py, bake-off round 1), 2 real in-reel editing, 3 long-form via ffmpeg, 4 multi-cam (sync by audio,
  diarization, angle choice by director rules), 5 move to Contabo (owner keeps the VPS; ask before any server change).
- Keys are in the owner's local `.env` (WA_TEST_BOT_TOKEN for @sligi_editor_test_bot, ANTHROPIC_API_KEY). Promo credit
  expires 2026-12-14. The bot runs on the owner's laptop via `run_bot.ps1` (Intel Core 5 120U, 16 GB, no GPU).
- Reusable assets found on the owner's PC (see chat research): rea-video (speakers/stems/faces/shots), ad-video-studio
  and motion-studio QA scripts, Mixkit SFX 6.6 GB + Video FX 6.1 GB on the Desktop, 201 Hebrew fonts in
  C:\Users\sa052\hebrew-fonts, SOUND-RULES.md in the X-ray workspace.

## FIRST: owner decisions of 2026-11-30 (read before anything else)
- The owner works ONLY with Claude now. Instinct (WhatsApp agent with server access) is out of the loop.
- Development moves to the owner's own computer ("שלומיס", folder `sligi-rebuild`) via Claude Code desktop.
  Keys live in a local `.env` (git-ignored) that the owner fills; never in git or chat.
- The bot @sligi_video_editor_bot is for the owner only, for 1-2 months of continuous improvement.
  Run `python3 -m editor.bot.test_bot` from the computer with WA_TEST_BOT_TOKEN and ANTHROPIC_API_KEY set.
  The Contabo server bot must stay OFF while the computer runs it (one poller per bot).
  Cloud Bot API = 20MB per file; for bigger files run a local telegram-bot-api on the computer
  (needs free api_id/api_hash from my.telegram.org) and set TELEGRAM_API_BASE (code already supports it).
- Claude budget: owner says use up to $100/month freely (`WA_LLM_CAP_USD`, default 100). He believes his API
  credit may expire within days: ask him to check console.anthropic.com -> Billing for balance and expiry,
  and spend it on the highest-value work first (moment-selection bake-off, director wiring).
- Learning loop: BUILT in session 3 (ratings + comments -> Claude prompt for moments/hooks + default style).
  Still open: turning comments into slop/craft rules, and per-reel render settings (caption size etc.) from comments.
- Status: bot verified end-to-end with the Telegram mock (`editor/bot/mock_telegram.py`): 3-min Hebrew audio ->
  1 reel in 6 min, 0 failures, peak RAM 6.9 GB. Claude path wired (`moments_llm`), never run with a real key yet.
- Plain, short Hebrew answers only. The owner does not read English; give click-by-click steps.

## FIRST: Telegram test bot (owner is waiting for this)
The owner created a separate test bot with @BotFather and saved its token as env var `WA_TEST_BOT_TOKEN`
in the `wa-editor` environment. Do NOT use the live bot @sligi_video_editor_bot (the Contabo server polls it;
a second poller breaks production). Owner chat id 8589910216 is the default in the code.
Steps: set up the container (section below), then run in the background:
`python3 -m editor.bot.test_bot` (long polling, owner only, jobs in `data/bot/jobs/<ts>/job.json`).
Cloud Bot API limit: downloads up to 20MB (ask for MP3 ~32kbps for a 1-hour podcast, or a Drive link; Drive
needs host `drive.usercontent.google.com` allowed via update_environment). Uploads up to 50MB.
Record per job: stage times, peak RAM/CPU, cost ($0, no LLM), failures -> PROGRESS.md. Answer only in Hebrew, simply.
Offline check: `python3 -m editor.bot.mock_telegram <port> <audio> "<caption>" <out_dir>` +
`TELEGRAM_API_BASE=http://127.0.0.1:<port> WA_TEST_BOT_TOKEN=dummy python3 -m editor.bot.test_bot`.
Three-style test was rendered with the fast path (luxury 278 s, viral 293 s, cinematic 370 s) and delivered;
viral-bold needs a re-render with the word-pop spacing fix (commit 0bad2d4).

## State in one paragraph
Branch `v2` holds the new engine: Python analysis + design-language-driven timeline builder + Remotion renderer
(`render/`). It produces real reels from real footage (talk with slides, Hebrew podcast audio) in several design
languages. There is no LLM in the loop yet: moments come from a heuristic miner and hooks are verbatim first
sentences, because `ANTHROPIC_API_KEY` is not in the environment. Production (`master`) is untouched; PR #1 (Hebrew
caption word-order fix) is open, not deployed.

## What works (verified by rendering and looking at frames)
- Media index `python3 -m editor.index.build <video|audio> <out.json> <lang>`: ASR words (ivrit-ai turbo for he,
  large-v3-turbo otherwise), loudness curve, shots, MediaPipe faces/people. Resumable per stage.
- Builder `editor/reel/build.py` (`build()` for video, `build_audio()` for audio-only) with layouts track /
  framed / stacked / fit, emphasis words, punch-ins, drift/push, intro + impact fx, captions, titles, lower third.
- Renderer `render/src/Reel.jsx` + `node scripts/render.mjs <timeline.json> <out.mp4> <publicDir>`;
  GPU effects need Chrome `gl=angle-egl` (set in `render/scripts/chrome.mjs`).
- Mastering `editor/podcast/run.py: master()` → −14 LUFS (measured −13.9).
- Languages in `design/languages/`: editorial-clean, bold-social, documentary-serif, tech-precise,
  luxury-minimal (0), cinematic (2), viral-bold (3).
- Capability cards `design/capabilities.json` (53, by meaning) + `search()` / `as_prompt()` in `design/capabilities.py`.
- Font library (46 OFL), effects registry (82 effects + 331 gl-transitions verified), catalogs in `catalog/`.
- onda components vendored (`render/src/vendor/onda`), 7/8 render with Hebrew via `OndaLab`.
- Tests: `python3 -m pytest -q tests` (v1 suite + `tests/test_v2_artdirect.py` + `tests/test_caption_bidi.py`).

## What does not work / known issues
- No LLM: `editor/llm/client.py` (hard $ cap), `editor/podcast/moments_llm.py`, `editor/evals/bakeoff_moments.py`
  are written but never run. Owner approved up to $20 from existing credit, first round ≤ $5.
- Render speed with the effect chain on 4 vCPU is very slow (a 25 s reel took > 10 min and had not finished when
  the session ended). Measure; options: render effects at half resolution, skip the chain when the look is neutral,
  more workers, or apply grade/grain in ffmpeg after render.
- Three-style test: luxury-minimal and viral-bold RENDERED (~13 min each on 4 vCPU, delivered to the owner, not in git);
  cinematic was still rendering when the session ended. Timelines: `experiments/2026-11-29/{luxury-minimal,viral-bold,cinematic}.json`. Old note: the
  session ended; final videos were NOT delivered yet. Previews are in `experiments/2026-11-29/*.jpg`.
- Hooks are verbatim (weak). Framed portrait crops the hair slightly. onda components are landscape-sized;
  chapter-card fails schema validation. Wikimedia Commons returns 429 to this environment.
- `exp/` (Instinct's experiment) is legacy; `app/` is the live bot (v1).

## Environment setup on the owner's Windows computer (session 3, 2026-11-30)
Repo: `C:\Users\sa052\עורך טלגרם\wa-editor` (not `sligi-rebuild`). Python 3.12 is `python` (never `python3`), Node 26,
ffmpeg 9 on PATH. No tesseract (only needed for the caption word-order test).
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-editor.txt anthropic pyarrow psutil pytest
cd render; npm ci; cd ..
$env:HF_HUB_DISABLE_XET="1"; .venv\Scripts\python -c "from huggingface_hub import snapshot_download as s; s('ivrit-ai/whisper-large-v3-turbo-ct2'); s('mobiuslabsgmbh/faster-whisper-large-v3-turbo')"
.venv\Scripts\python -m editor.corpus.fetch he-osim-history-ep137-uboats
.venv\Scripts\python -m editor.corpus.extract_arrow he-osim-history-ep137-uboats   # -> data/corpus/*.mp3
```
Run the bot: fill `.env` (copy `.env.example`), then `powershell -File run_bot.ps1`. Always `-X utf8` (Hebrew in files).
Tests on Windows: the v1 `app/` tests that import `fcntl` cannot run here (Linux server only; pre-existing).
Learning loop is live: see PROGRESS.md session 3 and `editor/feedback/store.py`.

## Environment setup for a fresh container
```
apt-get install -y tesseract-ocr tesseract-ocr-heb libegl1 libgles2
pip install -r requirements.txt -r requirements-editor.txt anthropic pyarrow
cd render && npm ci
HF_HUB_DISABLE_XET=1 python3 -c "from huggingface_hub import snapshot_download as s; s('ivrit-ai/whisper-large-v3-turbo-ct2'); s('mobiuslabsgmbh/faster-whisper-large-v3-turbo')"
python3 -m editor.corpus.fetch            # big video files; Commons items will 429
python3 -m editor.index.build data/corpus/en-38c3-beesat.mp4 data/index/en-38c3-beesat.json en   # ~25 min CPU
```
Hebrew podcast audio comes from HebDB on Hugging Face (internal testing only; see `editor/corpus/manifest.json`).
Network: environment `wa-editor` has the needed hosts; HF token is a network secret (set `HF_TOKEN=proxy-injected`).
The Anthropic key can only be an environment variable the owner adds; it is not set now.

## Next tasks, in priority order
1. Finish the three-style test: re-render the three timelines (`experiments/2026-11-29/render_all.sh`, fix paths),
   measure render time, inspect frames, fix, deliver the three videos side by side plus failures to the owner.
   If too slow, first implement the render-speed option above.
2. Podcast to reels on BEESAT with the new engine (`editor/podcast/run.py`, moments in
   `experiments/2026-11-29/en-38c3-beesat.moments_heuristic.json`), 2 languages; deliver incl. failures.
3. When `ANTHROPIC_API_KEY` exists: bake-off round 1 (cap $5) heuristic vs Haiku/Sonnet/Opus 5.5 for moments
   and hooks; then wire the Director: brief → `design/capabilities.search()` → language + tokens → timeline.
4. Build `catalog/capabilities.html` (`python3 design/build_capabilities_html.py <lab_dir> <styles_dir>`; needs
   lab PNGs regenerated with `render/scripts/lab-batch.mjs` and style stills).
5. Integrate the best onda components into Reel overlays with 9:16 sizes (highlight, word-stagger, stat-card,
   quote-card); vet Remocn/RemotionUI the same way (render with Hebrew, keep only what passes art direction).
6. OPEN_SOURCE.md §5 proofs: MediaPipe text-behind-subject, Depth-Anything-Small parallax, CLAP sound retrieval,
   senko diarization on Hebrew.
7. Telegram end-to-end with the new pipeline (test bot), then production cutover only with owner approval.

## Rules that must not be broken
Owner approval for: any paid API call or purchase, security changes, deploys/changes to `master`/server.
Only OFL/Apache/MIT/CC0/CC BY(-SA) assets; record source + licence. Deliver real videos including failures.
