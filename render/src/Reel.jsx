import React from "react";
import { AbsoluteFill, HtmlInCanvas, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig, interpolate, Easing, Audio, spring } from "remotion";
import { noise2D } from "@remotion/noise";
import { colorCorrection } from "@remotion/effects/color-correction";
import { noise as grainFx } from "@remotion/effects/noise";
import { vignette as vignetteFx } from "@remotion/effects/vignette";
import { zoomBlur } from "@remotion/effects/zoom-blur";
import { chromaticAberration } from "@remotion/effects/chromatic-aberration";
import { lightLeak } from "@remotion/effects/light-leak";
import { filmBurn } from "@remotion/effects/film-burn";
import { MotionScene } from "./motion/MotionScene.jsx";
import { GRAIN_PNG } from "./grain.generated.js";

// Reel v3. Every look comes from timeline.tokens (resolved from a design language); the timeline only says
// what happens when. Picture layer: clips (tracked reframe / fit / panels) inside one GPU effect chain
// (grade, grain, vignette, intro and impact effects from @remotion/effects). Type layer: captions
// (phrase, karaoke, word-pop), titles (underline, box, card, whisper), lower third, progress.

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" };
const bez = (s) => {
  const m = /cubic-bezier\(([^)]+)\)/.exec(s || "");
  if (!m) return Easing.linear;
  const [a, b, c, d] = m[1].split(",").map(Number);
  return Easing.bezier(a, b, c, d);
};
const lerpKeys = (keys, t, field, def) => {
  if (!keys || !keys.length) return def;
  if (t <= keys[0].t) return keys[0][field] ?? def;
  for (let i = 1; i < keys.length; i++) {
    if (t <= keys[i].t) {
      const a = keys[i - 1], b = keys[i];
      const u = Easing.inOut(Easing.cubic)((t - a.t) / Math.max(1e-6, b.t - a.t));
      return (a[field] ?? def) + ((b[field] ?? def) - (a[field] ?? def)) * u;
    }
  }
  return keys[keys.length - 1][field] ?? def;
};
const fontStack = (ty) => `"${ty.family}"${ty.latin_family ? `, "${ty.latin_family}"` : ""}, "Noto Sans Hebrew", sans-serif`;

// ---------- picture ----------
const punchZoom = (clip, t) => {
  let z = 1;
  for (const p of clip.punch || []) {
    const k = interpolate(t, [p.t, p.t + 0.12, p.t + p.d - 0.3, p.t + p.d], [0, 1, 1, 0], { ...clamp, easing: Easing.out(Easing.cubic) });
    z *= 1 + (p.amount - 1) * k;
  }
  return z;
};

// Audio of a piece cut out of a longer take: short ramps on cut edges (clip.fade_in / fade_out, in frames)
// so a cut never clicks. Returns a Remotion volume callback, or the plain number when there is nothing to ramp.
const pieceVolume = (o, base, fps) => {
  const n = Math.max(1, Math.round((o.out - o.in) * fps)), fi = o.fade_in || 0, fo = o.fade_out || 0;
  if (!fi && !fo) return base;
  return (f) => base * Math.min(1, fi ? (f + 1) / (fi + 1) : 1, fo ? (n - f) / (fo + 1) : 1);
};

// One source rectangle (normalised) mapped into a destination box (px), with optional slow zoom keys.
const Panel = ({ clip, panel, t, fps }) => {
  const z = lerpKeys(panel.keys, t, "zoom", 1) * (panel.punch ? punchZoom(clip, t) * (clip.zoom_mul ?? 1) : 1);
  const { x, y, w, h } = panel.dst; const s = panel.src;
  const scale = Math.max(w / (s.w * clip.sw), h / (s.h * clip.sh)) * z;
  const vw = clip.sw * scale, vh = clip.sh * scale;
  const left = w / 2 - (s.x + s.w / 2) * vw, top = h / 2 - (s.y + s.h * (panel.anchor_y ?? 0.5)) * vh + (panel.anchor_y !== undefined ? h * (panel.anchor_dst_y ?? 0.5) - h / 2 : 0);
  return (
    <div style={{ position: "absolute", left: x, top: y, width: w, height: h, overflow: "hidden", borderRadius: panel.radius || 0, background: "#000" }}>
      <OffthreadVideo src={staticFile(clip.src)} startFrom={Math.round(clip.in * fps)} endAt={Math.round(clip.out * fps)} volume={panel.audio === false ? 0 : pieceVolume(clip, clip.volume ?? 1, fps)}
        style={{ position: "absolute", left: Math.min(0, Math.max(w - vw, left)), top: Math.min(0, Math.max(h - vh, top)), width: vw, height: vh }} />
    </div>
  );
};

const Clip = ({ clip, W, H, ground }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig(); const t = frame / fps;
  if (clip.panels) return <AbsoluteFill style={{ background: ground }}>{clip.panels.map((p, i) => <Panel key={i} clip={clip} panel={{ ...p, audio: i === 0 }} t={t} fps={fps} />)}</AbsoluteFill>;
  const zoom = lerpKeys(clip.reframe?.keys, t, "zoom", 1) * punchZoom(clip, t) * (clip.reframe?.mode === "fit" ? 1 : (clip.zoom_mul ?? 1));
  const cx = lerpKeys(clip.reframe?.keys, t, "cx", 0.5), cy = lerpKeys(clip.reframe?.keys, t, "cy", 0.5);
  const fit = clip.reframe?.mode === "fit";
  const scale = (fit ? W / clip.sw : Math.max(H / clip.sh, W / clip.sw)) * zoom;
  const vw = clip.sw * scale, vh = clip.sh * scale;
  let left = W / 2 - cx * vw, top = H / 2 - cy * vh;
  if (!fit) { left = Math.min(0, Math.max(W - vw, left)); top = Math.min(0, Math.max(H - vh, top)); } else { left = (W - vw) / 2; top = (clip.reframe?.top ?? (H - vh) / 2) - (vh - clip.sh * (W / clip.sw)) / 2; }
  return (
    <AbsoluteFill style={{ overflow: "hidden", background: ground }}>
      <OffthreadVideo src={staticFile(clip.src)} startFrom={Math.round(clip.in * fps)} endAt={Math.round(clip.out * fps)}
        volume={pieceVolume(clip, clip.volume ?? 1, fps)} style={{ position: "absolute", left, top, width: vw, height: vh }} />
    </AbsoluteFill>
  );
};

// Envelope of a timed effect: 0..1..0 for impacts, 1..0 for intros.
const fxLevel = (fx, t) => fx.type === "intro"
  ? interpolate(t, [fx.s, fx.s + fx.d], [1, 0], { ...clamp, easing: Easing.out(Easing.cubic) })
  : interpolate(t, [fx.t, fx.t + 0.06, fx.t + fx.d], [0, 1, 0], { ...clamp, easing: Easing.out(Easing.quad) });

const Picture = ({ tl, T }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig(); const t = frame / fps;
  const W = tl.width, H = tl.height, L = T.look || {};
  const clips = (tl.clips || []).map((c, i) => (
    <Sequence key={"c" + i} from={Math.round(c.at * fps)} durationInFrames={Math.max(1, Math.round((c.out - c.in) * fps))}><Clip clip={c} W={W} H={H} ground={L.ground || "#000"} /></Sequence>
  ));
  if (!T.look || L.enabled === false) return <AbsoluteFill>{clips}</AbsoluteFill>;
  let zb = 0, ca = 0, leak = null, burn = null;
  for (const fx of tl.fx || []) {
    const k = fxLevel(fx, t); if (k <= 0.001) continue;
    if (fx.kind === "zoom-blur") zb = Math.max(zb, k * (fx.amount ?? 40));
    if (fx.kind === "chromatic") ca = Math.max(ca, k * (fx.amount ?? 10));
    if (fx.kind === "impact") { zb = Math.max(zb, k * (fx.zoom_blur ?? 0)); ca = Math.max(ca, k * (fx.chromatic ?? 0)); }
    if (fx.kind === "light-leak") leak = { progress: 1 - k, seed: fx.seed ?? 3, hueShift: fx.hue ?? 0 };
    if (fx.kind === "film-burn") burn = { progress: k * 0.85, seed: fx.seed ?? 2 };
  }
  const timedActive = zb >= 0.5 || ca >= 0.3 || leak || burn;
  // Fast path (default): the constant look is CSS filters + overlay layers; the GPU effect chain (about 5-7x slower
  // on CPU-only machines, measured 2026-11-29) runs only on frames where a timed effect is active.
  // T.look.exact = true forces the chain on every frame (reference renders).
  if (!timedActive && !L.exact) return <FastLook L={L} frame={frame}>{clips}</FastLook>;
  const effects = [
    colorCorrection({ ...(L.grade || {}) }),
    zoomBlur({ amount: zb, samples: 16, disabled: zb < 0.5 }),
    chromaticAberration({ amount: ca, disabled: ca < 0.3 }),
    lightLeak({ ...(leak || { progress: 0 }), disabled: !leak }),
    filmBurn({ ...(burn || { progress: 0 }), disabled: !burn }),
    vignetteFx({ amount: L.vignette || 0, disabled: !(L.vignette > 0) }),
    grainFx({ amount: L.grain || 0, seed: frame, disabled: !(L.grain > 0) }),
  ];
  return <HtmlInCanvas width={W} height={H} effects={effects}><AbsoluteFill>{clips}</AbsoluteFill></HtmlInCanvas>;
};

// Approximation of colorCorrection + vignette + grain with compositor-friendly CSS. Calibrated by eye against the
// exact chain (see experiments/2026-11-29/fastlook_vs_exact.jpg); exposure/contrast/saturation map directly,
// temperature/tint become a soft-light colour wash, blacks/shadows lift or crush via a matching overlay.
const FastLook = ({ L, frame, children }) => {
  const g = L.grade || {};
  const filter = [`brightness(${Math.pow(2, g.exposure || 0) * (1 + 0.5 * (g.highlights || 0) * 0.3)})`, `contrast(${g.contrast ?? 1})`,
    `saturate(${(g.saturation ?? 1) * (1 + 0.6 * (g.vibrance || 0))})`].join(" ");
  const temp = g.temperature || 0, tint = g.tint || 0;
  const wash = temp || tint ? `rgb(${Math.round(128 + 127 * Math.max(0, temp) + 40 * tint)}, ${Math.round(128 - 60 * tint)}, ${Math.round(128 + 127 * Math.max(0, -temp) + 40 * tint)})` : null;
  const lift = (g.blacks || 0) + 0.5 * (g.shadows || 0);
  const rnd = (n) => ((Math.sin(frame * 12.9898 + n * 78.233) * 43758.5453) % 1 + 1) % 1;
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ filter }}>{children}</AbsoluteFill>
      {wash && <AbsoluteFill style={{ background: wash, mixBlendMode: "soft-light", opacity: Math.min(1, 1.6 * Math.abs(temp) + 1.2 * Math.abs(tint)) }} />}
      {lift > 0 && <AbsoluteFill style={{ background: "#3a3a3a", mixBlendMode: "lighten", opacity: Math.min(0.5, lift * 3) }} />}
      {lift < 0 && <AbsoluteFill style={{ background: "#000", mixBlendMode: "multiply", opacity: Math.min(0.35, -lift * 1.4) }} />}
      {L.vignette > 0 && <AbsoluteFill style={{ background: `radial-gradient(ellipse 78% 62% at 50% 50%, transparent ${Math.round(62 - 20 * L.vignette)}%, rgba(0,0,0,${Math.min(0.95, 1.5 * L.vignette)}) 100%)` }} />}
      {L.grain > 0 && <AbsoluteFill style={{ backgroundImage: `url(${GRAIN_PNG})`, backgroundSize: "256px 256px", backgroundPosition: `${Math.round(rnd(1) * 256)}px ${Math.round(rnd(2) * 256)}px`,
        mixBlendMode: "overlay", opacity: Math.min(0.9, L.grain * 4.5) }} />}
    </AbsoluteFill>
  );
};

const Scrim = ({ T }) => T.color.scrim === "soft-bottom-gradient" ? (
  <AbsoluteFill style={{ background: "linear-gradient(to top, rgba(0,0,0,0.55) 0%, rgba(0,0,0,0.28) 28%, rgba(0,0,0,0) 48%)" }} />
) : null;

const Letterbox = ({ T, H }) => {
  const b = Math.round((T.look?.letterbox || 0) * H);
  return b > 0 ? (<><div style={{ position: "absolute", left: 0, right: 0, top: 0, height: b, background: "#000" }} /><div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: b, background: "#000" }} /></>) : null;
};

// ---------- type ----------
const Caption = ({ cap, T, dir }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig();
  const t = cap.s + frame / fps;
  const ty = T.type.caption, M = T.motion, C = T.caption;
  const d = Math.max(0.1, cap.e - cap.s);
  const ease = bez(M.easing), enter = Math.min(M.enter_ms / 1000, d * 0.4), exit = Math.min(M.exit_ms / 1000, d * 0.3);
  const pop = C.mode === "word-pop";
  const a = pop ? interpolate(t, [cap.e - exit, cap.e + 0.001], [1, 0], clamp) : interpolate(t, [cap.s, cap.s + enter, cap.e - exit, cap.e + 0.001], [0, 1, 1, 0], { ...clamp, easing: ease });
  const rise = pop ? 0 : (1 - a) * (M.rise_px || 0);
  const sc = !pop && M.scale_from && M.scale_from !== 1 ? interpolate(t, [cap.s, cap.s + enter], [M.scale_from, 1], { ...clamp, easing: ease }) : 1;
  const lines = [];
  for (let i = 0; i < cap.words.length; i += ty.max_words_per_line) lines.push(cap.words.slice(i, i + ty.max_words_per_line));
  const shadow = C.shadow === "none" ? "none" : T.color.scrim === "text-shadow" ? "0 4px 18px rgba(0,0,0,0.65), 0 0 3px rgba(0,0,0,0.85)" : "0 2px 8px rgba(0,0,0,0.35)";
  return (
    <div dir={dir} style={{ position: "absolute", left: T.safe.side, right: T.safe.side, top: C.y, transform: `translateY(${rise - ty.size * ty.line_height * lines.length / 2}px) scale(${sc})`,
      opacity: a, textAlign: "center", fontFamily: fontStack(ty), fontWeight: ty.weight, fontSize: ty.size, lineHeight: ty.line_height, color: T.color.text, textShadow: shadow,
      letterSpacing: ty.tracking ? `${ty.tracking}em` : undefined, textTransform: ty.uppercase ? "uppercase" : undefined }}>
      {lines.map((ln, li) => (
        <div key={li}>{ln.map((w, wi) => {
          const active = t >= w.s && t < w.e + 0.05, spoken = t >= w.s;
          let style = {};
          if (C.highlight === "opacity") style = { opacity: spoken ? 1 : C.inactive_opacity };
          if (C.highlight === "accent-fill" && active) style = { color: T.color.accent };
          if (C.highlight === "accent-underline") style = { opacity: spoken ? 1 : C.inactive_opacity, boxShadow: active ? `inset 0 -0.12em 0 ${T.color.accent}` : "none" };
          if (C.emphasis === "accent" && w.em) style = { ...style, color: T.color.accent };
          if (C.emphasis === "italic" && w.em) style = { ...style, fontStyle: "italic" };
          if (pop) {
            const k = spring({ frame: Math.round((t - w.s) * fps), fps, config: { damping: 13, stiffness: 240, mass: 0.6 }, durationInFrames: 10 });
            style = { ...style, display: "inline-block", opacity: spoken ? 1 : 0, transform: `scale(${spoken ? 0.7 + 0.3 * k : 0.7})`, transformOrigin: "50% 80%", marginInline: "0.14em", fontSize: w.em ? "1.12em" : undefined }; // emphasis grows through layout (font-size), never through transform, so neighbours move
          }
          return <span key={wi} style={style}>{w.w}{!pop && wi < ln.length - 1 ? " " : ""}</span>;
        })}</div>
      ))}
    </div>
  );
};

const Title = ({ title, T, dir }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig();
  const t = frame / fps, d = title.e - title.s;
  const ty = T.type.title, M = T.motion, ease = bez(M.easing), S = T.title || {};
  const en = Math.min(M.enter_ms / 1000, d * 0.4), ex = Math.min(M.exit_ms / 1000, d * 0.3);
  const a = interpolate(t, [0, en, d - ex, d + 0.001], [0, 1, 1, 0], { ...clamp, easing: ease });
  const base = { position: "absolute", left: T.safe.side, right: T.safe.side, top: S.y ?? T.safe.top + 40, opacity: a, textAlign: "center", fontFamily: fontStack(ty),
    fontWeight: ty.weight, fontSize: ty.size, lineHeight: ty.line_height, color: T.color.text, textWrap: "balance" };
  if (S.style === "box") { // loud: dark text on an accent block, slight tilt, springs in
    const k = spring({ frame, fps, config: { damping: 12, stiffness: 200, mass: 0.7 }, durationInFrames: 14 });
    return (<div dir={dir} style={{ ...base, transform: `rotate(${S.tilt ?? -2}deg) scale(${0.8 + 0.2 * k})` }}>
      <span style={{ background: T.color.accent, color: "#111", padding: "0.08em 0.28em", borderRadius: "0.14em", boxDecorationBreak: "clone", WebkitBoxDecorationBreak: "clone", lineHeight: 1.32 }}>{title.text}</span></div>);
  }
  if (S.style === "card" || S.style === "whisper") { // chapter card / quiet label: hairlines + tracked label + title
    const line = interpolate(t, [0.1, 0.1 + en * 1.6], [0, 1], { ...clamp, easing: ease });
    const labelTy = T.type.label || T.type.caption;
    return (<><AbsoluteFill style={{ background: "#000", opacity: a * (S.dim ?? (S.style === "card" ? 0.62 : 0)) }} />
    <div dir={dir} style={{ ...base, textShadow: "0 2px 16px rgba(0,0,0,0.5)" }}>
      {title.label && <div style={{ fontFamily: fontStack(labelTy), fontWeight: labelTy.weight, fontSize: Math.round(ty.size * 0.26), letterSpacing: "0.22em", textTransform: "uppercase", opacity: 0.82, marginBottom: "0.9em" }}>{title.label}</div>}
      {S.style === "card" && <div style={{ height: 2, width: `${line * 38}%`, background: T.color.text, opacity: 0.7, margin: "0 auto 0.5em" }} />}
      <div>{title.text}</div>
      {S.style === "card" && <div style={{ height: 2, width: `${line * 38}%`, background: T.color.text, opacity: 0.7, margin: "0.5em auto 0" }} />}
    </div></>);
  }
  const underline = T.color.accent_policy === "hook-underline-only" && title.role === "hook";
  const u = interpolate(t, [0.15, 0.55], [0, 1], { ...clamp, easing: ease });
  return (
    <div dir={dir} style={{ ...base, transform: `translateY(${(1 - a) * (M.rise_px || 0) * 2}px)`, textShadow: "0 3px 18px rgba(0,0,0,0.55)" }}>
      <span style={{ backgroundImage: underline ? `linear-gradient(${T.color.accent}, ${T.color.accent})` : "none", backgroundRepeat: "no-repeat",
        backgroundSize: `${u * 100}% 0.09em`, backgroundPosition: dir === "rtl" ? "right 92%" : "left 92%", paddingBottom: "0.06em" }}>{title.text}</span>
    </div>
  );
};

const LowerThird = ({ o, T, dir }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig(); const t = frame / fps, d = o.e - o.s;
  const M = T.motion, ease = bez(M.easing), ty = T.type.label || T.type.caption;
  const a = interpolate(t, [0, 0.4, d - 0.4, d], [0, 1, 1, 0], { ...clamp, easing: ease });
  const line = interpolate(t, [0.15, 0.7], [0, 1], { ...clamp, easing: ease });
  const start = dir === "rtl" ? "right" : "left";
  return (<div dir={dir} style={{ position: "absolute", [start]: T.safe.side, top: o.y, opacity: a, color: T.color.text, textShadow: "0 2px 10px rgba(0,0,0,0.5)", fontFamily: fontStack(ty) }}>
    <div style={{ fontWeight: Math.min(800, ty.weight + 100), fontSize: Math.round(ty.size * 1.0), letterSpacing: "0.02em" }}>{o.name}</div>
    <div style={{ height: 2, width: `${line * 100}%`, background: T.color.accent, margin: "8px 0" }} />
    {o.role && <div style={{ fontWeight: 400, fontSize: Math.round(ty.size * 0.72), opacity: 0.85, letterSpacing: "0.04em" }}>{o.role}</div>}
  </div>);
};

const Progress = ({ tl, T }) => {
  const frame = useCurrentFrame(); const { durationInFrames } = useVideoConfig();
  return <div style={{ position: "absolute", left: 0, top: 0, height: 8, width: `${(frame / Math.max(1, durationInFrames - 1)) * 100}%`, background: T.color.accent }} />;
};

// Audio-only sources (podcasts): a designed plate instead of footage.
const Plate = ({ tl, T }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig(); const t = frame / fps;
  const a = T.color.accent;
  const p = (seed, amp) => [50 + noise2D(seed, t * 0.05, 0) * amp, 50 + noise2D(seed, 0, t * 0.05) * amp];
  const [x1, y1] = p("a", 30), [x2, y2] = p("b", 34);
  const env = tl.audio?.envelope || []; const lv = env.length ? env[Math.min(env.length - 1, Math.floor(t * (tl.audio.envelope_fps || 10)))] : 0;
  return (
    <AbsoluteFill style={{ background: tl.background?.ground || "#0E1012" }}>
      <AbsoluteFill style={{ background: `radial-gradient(60% 45% at ${x1}% ${y1}%, ${a}3D 0%, transparent 70%), radial-gradient(55% 40% at ${x2}% ${y2}%, #ffffff14 0%, transparent 70%)` }} />
      <div style={{ position: "absolute", left: T.safe.side, right: T.safe.side, bottom: T.safe.bottom + 20, height: 6, background: "#ffffff1c", borderRadius: 3 }}>
        <div style={{ width: `${Math.min(100, 12 + lv * 88)}%`, height: "100%", background: a, borderRadius: 3, marginInline: "auto" }} />
      </div>
      {tl.background?.label && <div dir={tl.lang === "he" ? "rtl" : "ltr"} style={{ position: "absolute", left: T.safe.side, right: T.safe.side, top: T.safe.top - 40, textAlign: "center",
        fontFamily: fontStack(T.type.caption), fontWeight: 600, fontSize: Math.round(T.type.caption.size * 0.5), letterSpacing: 1, color: "#ffffffb0" }}>{tl.background.label}</div>}
    </AbsoluteFill>
  );
};

export const Reel = ({ timeline: tl }) => {
  const { fps } = useVideoConfig(); const T = tl.tokens; const H = tl.height; const dir = tl.lang === "he" ? "rtl" : "ltr";
  const seq = (o, i, key, el) => <Sequence key={key + i} from={Math.round(o.s * fps)} durationInFrames={Math.max(1, Math.round((o.e - o.s) * fps))}>{el}</Sequence>;
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {tl.background && <Plate tl={tl} T={T} />}
      {tl.audio && !tl.audio.segments && <Audio src={staticFile(tl.audio.src)} startFrom={Math.round(tl.audio.in * fps)} endAt={Math.round(tl.audio.out * fps)} />}
      {(tl.audio?.segments || []).map((g, i) => (
        <Sequence key={"a" + i} from={Math.round(g.at * fps)} durationInFrames={Math.max(1, Math.round((g.out - g.in) * fps))}>
          <Audio src={staticFile(tl.audio.src)} startFrom={Math.round(g.in * fps)} endAt={Math.round(g.out * fps)} volume={pieceVolume(g, 1, fps)} />
        </Sequence>))}
      {!tl.background && <Picture tl={tl} T={T} />}
      {!tl.background && <Scrim T={T} />}
      <Letterbox T={T} H={H} />
      {(tl.overlays || []).map((o, i) => o.type === "lower-third" ? seq(o, i, "o", <LowerThird o={o} T={T} dir={dir} />) : null)}
      {(tl.motion || []).map((s, i) => <Sequence key={"motion"+i} from={Math.round(s.s*fps)} durationInFrames={Math.max(1,Math.round(s.e*fps)-Math.round(s.s*fps))}><MotionScene scene={s} T={T} dir={dir} /></Sequence>)}
      {(tl.captions || []).map((c, i) => seq(c, i, "k", <Caption cap={c} T={T} dir={dir} />))}
      {(tl.titles || []).map((t, i) => seq(t, i, "t", <Title title={t} T={T} dir={dir} />))}
      {T.ui?.progress && <Progress tl={tl} T={T} />}
      {tl.music && <Audio src={staticFile(tl.music.src)} volume={tl.music.volume ?? 0.1} />}
      {(tl.sfx || []).map((x, i) => (   /* levels and fades are baked into each file by editor/sound/sfx.py */
        <Sequence key={"sfx" + i} from={Math.round(x.s * fps)} durationInFrames={Math.max(1, Math.round((x.e - x.s) * fps))}>
          <Audio src={staticFile(x.src)} />
        </Sequence>))}
    </AbsoluteFill>
  );
};
