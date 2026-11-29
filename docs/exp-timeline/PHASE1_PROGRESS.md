# Phase 1 progress log (branch exp/timeline-v3)
- Corpus: exp/corpus/MANIFEST.json (Wikimedia Commons, CC BY / BY-SA / CC0; source URL + license per clip). 7 clips so far (dev: dev00 dev01 dev03 dev04; held-out: held05 held09 held10). Commons returns HTTP 429 when parallelised: fetch one index at a time.
- exp/general/probe.py: generic media profile (faces, cuts, loudness, beats, exposure). Works on all 8 clips.
- exp/general/planner.py v0: instruction keywords -> energy/mood -> design (accent = complement of footage hue), per-segment framing (face-focus cover vs fit+blur), beat/scene-cut aligned cuts, exposure grade, loudness gain. No LLM, no per-video code.
- Render check round 2 (frames inspected, dev01 dev03 dev04 held09; held10 not yet fetched):
  OK: face-centred reframing of landscape talking head (dev01), per-segment fit for non-face scenes, no black reveal gap on dev01.
  FAILURES / TODO: (1) burned-in subtitles and lower-thirds get cropped (dev04, held09): needs text-region detection to choose fit; (2) fit+blur layout shows a small picture in a 1280px canvas: weak, needs zoom-to-content or split layouts; (3) a black wedge appears on a slash reveal after a fit segment (dev04 ~17s): overlap logic must extend the previous layer past the mask duration; (4) no captions yet (needs ASR; faster-whisper available locally, Hebrew accuracy unverified); (5) critic loop not built (Gemini cap about $0.288 left, Claude about $0.546 left, ask main before more spend); (6) no music/beat sync used in this round; (7) audio not listened to.

## Round 3 (planner + text-band detection + rule critic + loudnorm master)
- Burned-in text detection (exp/general/text_bands.py) flags dev04 and held09 (landscape with burned subtitles / lower-thirds) so the planner avoids cropping them.
- Rule critic (exp/general/critic_rules.py): black frames, loudness/clipping, flat frames, small-picture-on-canvas. Found: clipping after x4 gain (dev01, dev03) -> fixed by a final ffmpeg loudnorm master (I=-14, TP=-1.5, single pass). Single-pass result was -16.9 to -21.1 LUFS, below the -14 target: needs a two-pass linear loudnorm.
- Visual check (5 renders, frames inspected): BEST = dev01 (landscape talking head reframed to vertical, face centred, varied zoom, transitions). FAILURES: fit+blur layout on dev03, dev04, held09, held10 shows a small picture in a mostly blurred canvas (weak design). No captions (Hebrew ASR not wired). Cuts in fit mode have little visual variety. Music/beat sync not used.
- Next: smart "content zoom" and split layouts instead of tiny fit; two-pass loudnorm; ASR captions; Gemini visual critic within the remaining cap (about $0.288 left); more corpus (7 clips; target 12+).

## Round 4
- Planner: fit+blur replaced by stacked layout (full frame on top so nothing is cropped, zoomed content panel below with a slow pan, accent divider). dev03 (street footage) is clearly better: canvas filled, motion. held10 (slide/screen recording): the zoom panel crops text and is unreadable = failure; rule needed: text-heavy content must not get the zoom panel (use full-frame enlarge or highlight crop of one text region).
- Two-pass loudnorm master (exp/general master.sh pattern): result about -17 LUFS, not -14 (linear mode falls back because of the true-peak limit on dynamic sources). Still below target; needs a limiter before normalisation.

## Round 5
- Slide/screen content ("doc" layout): shown whole and legible (held10), but small on canvas: inherent limit of landscape slides in 9:16.
- Gemini visual critic on dev01 (cost $0.0072, Gemini total now $0.0196): overall 4/10; real findings: no captions, slats transition across the face, red cast from added saturation. It also reported a "warp ripple" and a "film scratch" effect that the timeline does not contain: critic hallucinations, so critic output must be cross-checked against the timeline before acting.
- ASR: ivrit-ai whisper-large-v3 and turbo ct2 models downloaded locally (not committed) but local box (2GB RAM) OOMs; server has about 2.4GB free while production runs, so not run there. Captions for corpus clips are therefore not generated (no invented text). Needs a GPU/serverless ASR (approval) or a safe memory window on the server.
- Corpus: Commons rate-limits (429). archive.org Hebrew items are uploader-declared CC0/PD (children DVDs etc.), provenance doubtful, not used.

## Round 6 (final of this session)
- ASR on the server: ivrit-ai whisper-large-v3-turbo ct2, venv /opt/exp-editor/asrvenv, run only through /opt/exp-editor/gen/runasr.sh (cgroup MemoryMax 2.5GB, no swap, nice, one clip at a time, needs >3.5GB free). 1.5GB cap OOM-killed the model load. wa-editor stayed active throughout; free memory stayed above 3.6GB. Wall time about 35-40s per 20s clip.
- tg-38 ivrit transcript: 46 words, same content as the previously verified ASR (spelling variants only, e.g. טלגרם). dev04: matches the burned-in subtitles. dev01 (Hebrew + Russian): garbage, mean word p 0.60, rejected by the gate: no captions. held05/held09: 0 words (no speech detected / TV music).
- Generic planner on tg-38 with the same instruction path as other clips (no tg-38 code): Hebrew captions below the face, face-safe transitions, correct grade. Compare with hand-directed v3: v3 has richer effects (collage, keyword pops, music); the generic result is cleaner but plainer.
- Remaining gaps vs reference level: no music/beat use in the generic path, no keyword emphasis, loudness -17..-18 LUFS (target -14), stacked layout is functional not beautiful, only 7 corpus clips, Gemini critic hallucinates effects, no LUT grading, no object tracking beyond a Haar face box.
