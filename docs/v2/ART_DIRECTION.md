# Art Direction & Anti-AI-Slop Engine

Goal: every output looks like a professional designer and editor made it, not a template or an AI.
This layer sits between the Director and the Renderer. It does not slow the end-to-end path: v1 ships
with a small, high-quality set, and grows behind the same interfaces.

## Where it plugs into the architecture

```
Media Index ──► Director: concept ──► ART DIRECTOR: pick/derive a design language + tokens
                                     │
                                     ▼
              Director: assembly (tool ops) ──► token-resolved primitives ──► Renderer
                                     ▲                                    │
                                     └──── Design Critic + rule critic ◄──┘ (preview frames)
```

- **Design language** (chosen per video by the Art Director step, from the concept): a set of principles plus
  parameter ranges, not a template. Example: "Swiss editorial": grid-locked, one sans family in 2 weights,
  generous negative space, cuts over transitions, motion = linear slides only, 1 accent colour.
- **Design tokens** (resolved per video): colour (derived from footage + language), type scale, spacing,
  composition grid and safe zones, motion (durations, easings, stagger), audio feel. Primitives never contain
  literal styles; they read tokens. This is what makes outputs coherent and non-generic.
- **Primitives** read tokens and expose only meaningful parameters to the Director.

## Components

| Component | v1 (ships with the first end-to-end) | Later |
|---|---|---|
| Font library | 12-16 OFL families (Hebrew + Latin), classified by voice and role, licence recorded from the package | Specimen-based pairing scores, variable-axis use |
| Typography engine | Hebrew-first type scale, weight hierarchy, line length, balanced line breaks, RTL/LTR mixing with bidi isolation, numerals, punctuation rules | Optical kerning tweaks, niqqud handling, per-language tracking |
| Design languages | 4-5 languages written as principles + ranges | Learned languages from the owner's references |
| Tokens | colour / type / space / grid / motion / audio, resolved per video | Per-shot adaptation (contrast against background) |
| Anti-slop rules | Machine-checkable rule list (below) enforced in the validator and the critic | Learned penalties from owner rejections |
| Design critic | Rule checks + VLM review on contact sheets with a rubric (hierarchy, restraint, consistency, finish, originality) | Calibrated against owner ratings |
| References library | Curated notes on professional practice and licence-clean example frames | Owner's favourite videos analysed into a personal language |
| Visual catalog | Local HTML catalog rendered by the real renderer: fonts, caption styles, motion, languages | Side-by-side language comparisons on the same footage |

## Principle (owner, 2026-11-29): prevent cheap design, never creativity
Anti-slop is a craft check. It must not make videos boring. When the content calls for it the edit should be bold
and impressive; when it does not, clean and premium. Each video gets an **intensity level** (0-3) from the Art
Director; rule budgets below scale with it. A rich edit passes when its effects are motivated, consistent and
finished. What fails is the cheap look: unmotivated presets, inconsistency, clutter, illegibility, default styling.

## Anti-AI-slop rules (v1, enforced; budgets are for intensity 1 and scale up with the dial)

Typography
- At most 2 families per video (3 only if one is a numeric/mono utility). At most 3 weights in total.
- One clear hierarchy: one dominant element per frame. No two competing headlines.
- No default fonts (Arial, Noto Sans as display, Roboto). No faux bold/italic. No all-caps Latin longer than 3 words.
- Caption groups: 1-2 lines, 2-5 words per line, never an orphan word, never across a cut unless the sentence spans it.
- Mixed Hebrew/English: each run isolated; punctuation follows the paragraph direction.

Colour
- Palette from the footage + language: 1 accent at most, used for meaning (emphasis, brand), not decoration.
- No rainbow emphasis, no neon glow, no gradient text, no purple-to-blue gradients unless the footage itself is that.
- Text contrast ≥ 4.5:1 against the measured background behind it.

Motion
- Every animation must have a reason tied to content (beat, word stress, scene change, reveal). Idle motion is banned.
- One entrance style per video for captions, one for titles. No mixing pop, bounce, typewriter and glitch.
- Durations from the motion tokens (e.g. 180-320 ms UI-scale moves); no default 1 s fades; no bounce on serious content.
- Transitions: cuts by default. A designed transition needs a motivation (time jump, topic change, beat drop). Max ~1 per 8-10 s.
- No camera shake, glitch, light leaks, film scratches, zoom-pulses on every word: the classic auto-edit look.

Composition
- Respect safe zones of the target platform; keep faces clear of text (eyes-to-chin box).
- Negative space is a feature: no stickers, emojis, arrows or icons unless the content needs them.
- Consistent margins and baseline across the whole video.

Sound
- SFX only on motivated events, and sparse. No whoosh on every cut.

## Design critic rubric (scored 1-5, with evidence)
1. Hierarchy: one clear focal point per moment.
2. Restraint: nothing that could be removed without loss.
3. Consistency: same type, spacing, motion grammar throughout.
4. Finish: alignment, kerning, line breaks, timing precision.
5. Originality vs genericness: would this look like a stock auto-edit?
6. Fit: does the language fit the content and the brief?
Every finding must point at a timeline element and a frame time; otherwise it is discarded.

## Learning the owner's taste
- Owner sends videos he likes (any time). The system extracts: pacing (shot length distribution), caption
  style (size, weight, position, grouping, animation), colour stats, transition usage, music energy.
- These become a "personal language" with ranges, and the critic gains rules from his rejections.
- Nothing is copied 1:1 from references; they inform principles and ranges.

## Visual catalog
`catalog/` is generated by the real renderer (Remotion stills and short loops), never mocked:
fonts (Hebrew + Latin specimens), caption styles, title systems, motion grammars, and each design language
applied to the same sample footage. Open `catalog/index.html` locally after `npm run catalog`.
