# Open Source First: research, hands-on proof and decisions (2026-11-29)

Owner's strategy: reuse the best existing projects; our edge is the creative intelligence that orchestrates them.
Research and comparison only at this stage: nothing in the current system is deleted or replaced before a real
proof of capability. Evidence levels: **[tested]** = run in this environment; **[repo]** = read from the project's
repo/licence/package by a research agent; **[unverified]** = from search excerpts or memory.

## 1. Decision on the base: keep Remotion, add libraries; HyperFrames as a second renderer to evaluate
| Criterion | Remotion + libraries (current) | HyperFrames (HeyGen) | Adopt a whole project |
|---|---|---|---|
| Licence | Free for individuals / ≤3 people; paid above [repo] | Apache-2.0; bundles GSAP ("standard no-charge", not OSI) [repo] | OpenShorts MIT core; OpenMontage AGPL-3.0 (blocked) [repo] |
| Ready-made pool | 82 effects + 331 GL transitions verified in our engine [tested]; Remocn (claims 935), RemotionUI (206), onda (70+18), remotion-bits (66) [repo] | 456 registry items: 17 caption styles, 13 transition packs, lower thirds, kinetic type, 3D titles [repo] | Small, fixed looks |
| LLM authoring | Typed components + schema: fits our JSON director | Free-form HTML + GSAP: best for agent-written scenes | Prompt-driven, not our schema |
| Hebrew / RTL | Works [tested]; official RTL guidance | Works [tested, one scene]; no RTL guidance, Latin-designed presets [repo] | libass or Latin fonts; untested |
| Speed, 10 s 1080x1920 text scene, same loaded 4-vCPU box | 43.5 s (7 s bundle + 36 s render) [tested] | 23.9 s [tested] | n/a |
| Maturity | 4.0.547, large production history | 0.9.106, 8 months old, 689 npm versions (churn) [repo] | Mixed |
| Migration cost | None | High: renderer, effects adapters, critics | Very high; loses the token-driven director |

Hands-on notes on HyperFrames **[tested]**: Hebrew karaoke scene rendered correctly and ~1.8x faster than our
Remotion path on a DOM-only scene (one test; no video layers, no shader effects; the box was busy). Side effects to
know: `hyperframes init` silently installed six agent skills into `~/.claude/skills` (removed) and the CLI has
telemetry on by default (`HYPERFRAMES_NO_TELEMETRY=1`, `HYPERFRAMES_SKIP_SKILLS=1` set for tests). Its README funnels to
paid Studio/cloud features.

Verdict: no whole project is provably better than the current pipeline, and none has our design-token director.
HyperFrames is credible enough to keep testing as (a) a faster renderer for text/graphics-only scenes and
transparent overlays composited into the main render, and (b) a source of presets. A switch of base would need a
second proof: the same full reel (video + captions + transition + effect) in both, compared on quality and time.

## 2. Verified in our engine already [tested]
- `@remotion/effects`: 82/89 effects render (needs Chrome `gl=angle-egl`). `design/effects.json`, `catalog/effects/`.
- `gl-transitions` 3.4.0 (MIT/BSD): 331/339 render through our adapter on real frames with Hebrew text.
- `@remotion/transitions` shader presentations; `@remotion/motion-blur`, `@remotion/noise`, `@remotion/layout-utils` installed.

## 3. Adopt list (what each replaces that we would otherwise build)
Rendering and motion (all [repo], to be vetted visually against ART_DIRECTION.md before exposure to the Director):
1. **Remocn** (MIT): text animations, transitions, caption components, copied as owned source.
2. **onda** (MIT, one author, idle 5 months): scene cards, lower thirds, Ken Burns, parallax; its
   component + Zod schema + meta.json pattern maps 1:1 to Director tool schemas. Copy and own; needs an RTL wrapper.
3. **RemotionUI** (MIT): social-clip, caption-scene, audiogram pieces.
4. `@remotion/captions` + template-tiktok paging logic; `@remotion/rounded-text-box`, `@remotion/rough-notation`,
   `@remotion/animated-emoji`, `@remotion/sfx`, `@remotion/lottie`, `@remotion/gsap` (+ SplitText).
5. `@remotion/three` + **troika-three-text** (MIT, bidi support) for Hebrew 3D titles, after a CPU speed test.
6. **HyperFrames registry** as preset source / overlay sub-renderer (see §1).
7. **OpenTimelineIO** (Apache-2.0) for export to Premiere/Resolve when a human wants to finish an edit.
Editing intelligence (ideas and modules, not whole projects):
8. **OpenShorts** (MIT core): moment ranking, active speaker, two-speaker split layout, grounded hooks.
9. **video-use** (MIT): packed transcript, timeline view, self-evaluation at cut boundaries → for our critics.
10. **auto-editor** (Unlicense): dead-air first pass.
Models (licence of code AND weights checked [repo]):
| Capability | Pick | Licence | CPU? | Est. GPU cost / 45 s reel |
|---|---|---|---|---|
| Person matte, fast (text behind subject) | MediaPipe selfie/multiclass | Apache-2.0 | yes | — |
| Person matte, quality | BiRefNet-portrait | MIT | no | ~$0.07 |
| Object mask tracking | SAM 2.1 small (or EdgeTAM on CPU, to test) | Apache-2.0 | no | ~$0.03 |
| Depth per shot → parallax | Depth-Anything-V2-**Small** / DA3-Base + three.js displacement | Apache-2.0 | yes | — |
| Depth per frame | Video-Depth-Anything-**Small** | Apache-2.0 | no | ~$0.02 |
| Music/SFX retrieval by mood | LAION CLAP | CC0 / Apache-2.0 | yes | — |
| Laughter / applause cues | YAMNet (MediaPipe audio) | Apache-2.0 | yes | — |
| Beats | beat_this | MIT | yes | — |
| Speech cleanup | DeepFilterNet | MIT/Apache | yes | — |
| Diarization | senko (test on Hebrew) or pyannote community-1 | MIT / CC-BY-4.0 | yes | — |
| Active speaker | LR-ASD | MIT | to test | — |
| Shot tags, B-roll retrieval | SigLIP 2 base | Apache-2.0 | yes (offline) | — |
| Slow motion | RIFE | MIT | no | ~$0.02 |
| Music generation (optional) | ACE-Step 1.5 | MIT | no | ~$0.02 |
| Hebrew OCR | Tesseract heb (PaddleOCR has no Hebrew) | Apache-2.0 | yes | — |
Sound library seed: Sonniss GDC bundles, Kenney, OpenGameArt CC0 [unverified terms; read before use].

## 4. Licence traps found (do not use in the product)
- Non-commercial weights behind permissive code: Depth-Anything-V2 Base/Large, Video-Depth-Anything Base/Large,
  RMBG-2.0, MatAnyone, MusicGen/AudioGen, MMAudio, madmom models (→ all-in-one), Qwen2.5-VL-3B, Depth Pro (conflict).
- Copyleft: OpenMontage, OpenChatCut, podcli (AGPL); mosaico, pedalboard, matchering, RVM (GPL-3); DepthFlow (AGPL).
- Special terms: react-bits (Commons Clause), Twick (SUL), designcombo editor (custom), OpenShorts `cloud/` (commercial),
  Freesound **API** (non-commercial even for CC0 sounds), BBC SFX, YouTube Audio Library off YouTube, Uppbeat free.
- Stars mislead: video-use (31.7k stars, 23 commits), MoneyPrinterTurbo (template generator), OpenCut (mid-rewrite).

## 5. Proofs still owed before any switch or large adoption
1. Same full reel in Remotion vs HyperFrames (video + captions + shader transition + grade): quality, time, RAM.
2. Remocn / onda / RemotionUI: render 20-30 candidates on our footage with Hebrew; keep only what passes art direction.
3. Text-behind-subject with MediaPipe matte on CPU; parallax from Depth-Anything-Small on one shot.
4. CLAP retrieval over a small licensed SFX/music set; senko vs pyannote on a Hebrew podcast.
