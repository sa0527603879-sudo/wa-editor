# wa-editor: instructions for Claude sessions

Owner: Shlomo (works alone). **Always answer him in Hebrew.** Code, commits and these docs stay in English.

## Start of every session
1. Read `docs/v2/HANDOFF.md` first, then `docs/v2/PROGRESS.md` (state, last session, next steps). It is the source of truth for where work stopped.
2. Read `docs/v2/PLAN.md` (architecture, milestones, metrics) and `docs/v2/ART_DIRECTION.md` when touching visuals.
3. Work on branch `v2` (or a feature branch off it). `master` is what production runs.
4. Before ending a session: update `docs/v2/PROGRESS.md` (what changed, what was verified, what is next, open questions) and push.

## Authority (from the owner, 2026-11-29)
- Proceed autonomously on technical decisions and milestones. Do not stop for approval on code/design choices.
- **Needs explicit owner approval:** any spending (API calls that bill, purchases of fonts/assets/servers, enabling Gemini billing), security changes, and significant changes to production (deploys to the server, changes to the live bot on `master`).
- Free development is approved. The Claude API budget frame is ~$100/month and infra ~$20/month, but each new paid activation still needs an explicit yes.
- No paid fonts or assets without approval. Only licences that allow modification and commercial use (OFL, Apache, CC0, CC BY/BY-SA). Record source + licence for every asset.
- Do not upgrade servers for now.

## Deliverables the owner expects
- At every significant step, real videos produced by the system itself, including failure examples. Send them with SendUserFile and list them in PROGRESS.md.
- Model mix is not fixed: compare models on quality and cost and choose by measurement.
- Podcast-to-reels quality is a top priority (moment selection, context, hooks, creative editing).
- Art direction matters as much as correctness: outputs must not look AI-generated (see ART_DIRECTION.md).

## Environment notes
- Remotion render: needs Chrome; in cloud sessions use `CHROME=/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell` (path may change; look under /opt/pw-browsers).
- OpenCV: MediaPipe pulls opencv 5 (no CascadeClassifier); old exp/ code needs <5. New code uses MediaPipe + ffmpeg decode. MediaPipe needs `apt-get install libegl1 libgles2`.
- Hugging Face: token is a network secret (proxy-injected); use `HF_HUB_DISABLE_XET=1` if Xet hosts fail. Wikimedia Commons rate-limits this egress (429, Retry-After 600).
- Tesseract with `heb` is used for the Hebrew word-order check (`apt-get install tesseract-ocr tesseract-ocr-heb`).
- Git tags cannot be pushed through the session proxy; use `backup/*` branches.
- PRs: `gh pr create` is blocked (GraphQL); use `gh api repos/sa0527603879-sudo/wa-editor/pulls -f ... -F draft=true`.
- Never put keys in files, commits or chat. Keys come from the environment's secure credential store.
