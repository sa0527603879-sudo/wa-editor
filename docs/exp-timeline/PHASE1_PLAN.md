# Phase 1 plan: professional-editor quality (research only, no code, no spend)

Status: PLAN, awaiting Shlomo's approval. Branch exp/timeline-v3. Nothing here was built. Search excerpts were read from the live sources below (2026-11-29); anything marked [unverified] was not confirmed.

## Principle (from Stage 0 result)
Stage 0 proved the chain works but v3 was "safe, not impressive": the critic removed effects. Phase 1 changes the loop from "detect problem -> delete" to "detect problem -> improve" (move, re-time, re-style, mask around the face). The end title is removed for now; future titles only when they serve the content.

## 1. Design and Hebrew typography engine
- Today: one font (Rubik), CSS word animation in Remotion.
- Plan: a "design system" JSON per video (type scale, 2-3 font pairs, colour palette from the footage, safe zones, caption presets). Fonts via @remotion/google-fonts loadFont/loadVariableFont (blocks the render until the font is ready, supports subsets and variable weights) https://www.remotion.dev/docs/google-fonts/load-font and /load-variable-font. Candidate Hebrew-capable families to test: Rubik, Heebo, Assistant, Secular One, Suez One, Frank Ruhl Libre, Miriam Libre, Bellefair [unverified glyph coverage, test on real Hebrew incl. niqqud].
- Keep browser text rendering (Remotion) for captions: libass has known RTL problems (karaoke reverses order, base direction issues): https://github.com/libass/libass/issues/406 and https://github.com/kajisho5/ffmpeg-skill/issues/623. So no ASS/ffmpeg drawtext for Hebrew.
- Rules the Director must apply: caption in safe zone below face, max 2 lines, 2-4 words per group, highlight by meaning (not random), stroke/shadow by background luminance, no text over eyes-to-chin box (from subject tracking, section 5).
- Success metric: 0 text-over-face frames; 0 clipped glyphs; Hebrew order correct in 100% of caption groups; human blind rating.

## 2. Animation, composition, layers, masks, transitions
- Keep Remotion (React, deterministic). Add @remotion/transitions (TransitionSeries, timing presets) https://www.remotion.dev/docs/transitions/ and shader/WebGL transitions via HTML-in-canvas presentations https://www.remotion.dev/docs/transitions/make-html-in-canvas-presentation and https://www.remotion.dev/docs/shaders (render needs --gl=angle).
- Add: motion-graphics library of presets (lower thirds, kinetic type, callouts that point at the subject instead of covering it), animated masks that track the subject (needs section 5), speed ramps, parallax with a subject matte, match cuts.
- "Improve, don't delete" rule: a collage/mirror effect that blocks the face is re-composed (smaller tiles, face kept visible) rather than removed.
- Alternatives: editly (MIT, last npm release Dec 2022, effectively stale), MoviePy (MIT, 2.2.1 May 2025, weaker motion graphics), Shotstack/Creatomate (hosted, per-minute fees), ffmpeg-only (fast but poor typography). Source comparison: https://reelsdk.com/best/open-source-video-editing-libraries , https://shotstack.io/pricing/ . Verdict: stay on Remotion + ffmpeg. Licence: Remotion needs a company licence above the free-tier conditions, check https://www.remotion.dev/pricing before any commercial use.
- Metric: transition variety >=4 types per video with none obscuring the face; render time <= 2x video length on the server.

## 3. Colour grading
- Today: CSS filter grade (basic).
- Plan: real 3D LUT grading with ffmpeg lut3d (.cube/.3dl) https://ffmpeg-cookbook.com/en/articles/lut3d-filter/ , applied in a final ffmpeg pass (or pre-grade of the source). Steps: auto-exposure/white-balance normalisation, then a look from a small library of licence-clear LUTs (or LUTs we generate), skin-tone protection. Gemini describes the footage colour problems; Director picks look + strength; critic checks skin tones and clipped highlights.
- Limits: LUT licences must allow commercial use [unverified per pack]; no HDR/log source handling in phase 1.
- Metric: histogram clipping < 2% of pixels; skin-tone hue within a target band; blind A/B vs ungraded.

## 4. Audio and music sync
- Beats: beat_this (ISMIR 2024, accurate beat/downbeat tracking without DBN) https://github.com/cpjku/beat_this/ ; fallback librosa. Cuts and hits snap to beats/downbeats; music chosen or time-stretched to fit.
- Mix: loudness normalisation to a platform target with ffmpeg loudnorm/pyloudnorm (target around -14 LUFS for reels is what the reference measured; verify per platform [unverified]); sidechain ducking of music under speech; speech cleanup (denoise) [tool choice to test]. Optional stem separation with Demucs v4.1 (MIT, repo no longer maintained by Meta, fork adefossez/demucs) https://pypi.org/project/demucs for finding drum hits in music.
- Limits: I cannot listen; audio quality needs a human or a measured proxy (LUFS, clipping, speech/music ratio). Never conceal defects.
- Metric: >=80% of cuts within 60ms of a beat; integrated loudness within 1 LU of target; no clipping; speech-to-music ratio >= 12 dB during speech.

## 5. Visual understanding and tracking
- Today: Gemini gives one static subject box per shot.
- Plan: per-frame face/subject tracking with MediaPipe or a YOLO face model (CPU, free) for the "keep-out" box; SAM 2 (Apache-2.0) for subject matte/masks when parallax or text-behind-subject is wanted https://github.com/facebookresearch/sam2/ , transformers docs https://huggingface.co/docs/transformers/model_doc/sam2_video . SAM 2 wants a GPU; on the CPU-only server it is slow [unverified], so run it only for short clips or offline.
- Gemini stays the "semantic" layer (story, emotion, key moments); local models do geometry. Gemini video input: 1 fps default, media_resolution controls tokens https://aistudio.google.com/docs/video-understanding , https://aistudio.google.com/docs/media-resolution .
- Metric: face box IoU vs hand labels >= 0.8 on a test set; text/face overlap = 0.

## 6. Director and self-critique
- Director (Claude) gets: Gemini analysis, tracked boxes, beat grid, design system, a menu of effect presets with their constraints. Output stays compact (word indexes, preset names, parameters) because Hebrew costs many output tokens (call 1 failed this way).
- Critic (Gemini, cheap) returns problems AND a typed fix per problem (move / resize / retime / recolour / replace), and a "must keep" list of the director's intentional effects. Director may only delete an effect if no fix works; each deletion needs a reason logged.
- Two-pass loop max: render -> critic -> patch (JSON diff, not a full re-generation, to save tokens) -> render. Stop when score >= target or after 2 loops.
- Add a rubric tied to the reference-level video (rhythm, composition, colour, typography, transitions) and a human-calibrated score so the critic's 4/10 vs 7/10 means something.
- Metric: critic score rises each loop; number of effects kept >= 80%; human rating >= reference - 1.

## 7. API cost optimisation
- Measured Stage 0: Gemini $0.0124 total, Claude Opus 5.5 $0.454 total (one failed call $0.196) per video experiment.
- Levers: (a) Claude prompt caching for the fixed spec/preset catalogue https://platform.claude.com/docs/en/build-with-claude/prompt-caching ; (b) Batch API 50% off for non-interactive work https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence ; (c) patch-style fix calls instead of full regeneration; (d) Sonnet 5.5 ($2/$10 per M) for fixes, Opus for the first plan; (e) Gemini low media_resolution and fps for the critic, and a 540p proxy; (f) local tools (MediaPipe, librosa, whisper) instead of LLM calls; (g) hard cost gate per video (already built: exp/director/gate.py).
- Prices read 2026-11-29: https://platform.claude.com/docs/en/about-claude/pricing ; https://ai.google.dev/gemini-api/docs/pricing .
- Transcription: ivrit-ai Whisper large-v3 Hebrew fine-tune with word timestamps https://huggingface.co/ivrit-ai/whisper-large-v3 , https://github.com/ivrit-ai/ivrit-py ; needs a GPU or is slow on CPU [unverified]; serverless option https://github.com/ivrit-ai/runpod-serverless (would be a paid service: needs approval).
- Target: < $0.50 per 20-second video all-in; hard cap per run enforced in code.
- Constraint: today the Claude credit is promo only ($98.62 left, expires Dec 14 2026) with no payment method; production use needs a decision on funding.

## 8. Generalisation test plan
- Test set (needs Shlomo's footage, none was used beyond tg-38): >= 10 videos: talking head indoor/outdoor, low light, two speakers, screen recording, noisy audio, landscape, no speech, music-only, very short, very long.
- Rule: zero video-specific code. The same pipeline + config only; failures logged as a class, not patched per video.
- Metrics per video: render success, cost, time, face-overlap frames, caption accuracy (WER vs ASR reference), beat-sync %, loudness, critic score, plus blind human rating 1-10 on a sample.
- Pass bar for Phase 1: >= 8/10 videos render without manual intervention, 0 invented caption text, avg cost < $0.50, avg human rating >= 7.

## Roadmap (do not build now): Podcast to Reels
Full podcast in, autonomous series of reels out. Needs: long-form transcription, topic/moment scoring, speaker-aware 9:16 reframing, per-reel hook, series branding, dedupe, review queue. Existing open-source references to study, not adopt blindly: https://github.com/FujiwaraChoki/supoclip , https://github.com/Chamanrajragu/purffle-shorts . Depends on Phase 1 quality first.

## Phasing and limits
1) design system + tracking + critic-improve loop (highest visible gain); 2) LUT grading + beat sync + loudness; 3) shader transitions + SAM2 matte; 4) generalisation run. No code until approved. Spend: free local tooling; model calls only within caps he sets.
