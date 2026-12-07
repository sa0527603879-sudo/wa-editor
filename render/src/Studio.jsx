import React, { useEffect, useState } from "react";
import { AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig, interpolate, Easing, continueRender, delayRender } from "remotion";
import { noise2D } from "@remotion/noise";

// Studio v1: the modular engine's renderer (talking-head pro + luxury visual).
// Layers, back to front: plate (studio set) -> depth type -> picture clips (subject with alpha, or full frames)
// -> bottom fade -> look -> front type -> transition fx. Audio is one premixed file (editor/engine/mix.py).
// Everything is timeline data; nothing here decides *what* happens, only how it looks.

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" };
const ez = Easing.inOut(Easing.cubic);
const lerpKeys = (keys, t, f, def) => {
  if (!keys || !keys.length) return def;
  if (t <= keys[0].t) return keys[0][f] ?? def;
  for (let i = 1; i < keys.length; i++) {
    if (t <= keys[i].t) {
      const a = keys[i - 1], b = keys[i];
      const u = (b.ease === "cut") ? 1 : ez((t - a.t) / Math.max(1e-6, b.t - a.t));
      return (a[f] ?? def) + ((b[f] ?? def) - (a[f] ?? def)) * u;
    }
  }
  return keys[keys.length - 1][f] ?? def;
};

// ---------- fonts (FONTS_MASTER files shipped with the timeline) ----------
const useFonts = (fonts) => {
  const [handle] = useState(() => delayRender("fonts"));
  useEffect(() => {
    Promise.all((fonts || []).map((f) => new FontFace(f.id, `url(${staticFile(f.src)})`).load().then((ff) => document.fonts.add(ff))))
      .then(() => continueRender(handle)).catch((e) => { console.error(e); continueRender(handle); });
  }, []);
};

// ---------- picture ----------
const Plate = ({ p, W, H }) => {
  const frame = useCurrentFrame(); const { fps, durationInFrames } = useVideoConfig();
  const u = frame / Math.max(1, durationInFrames);
  const z = 1.04 + (p.drift ?? 0.03) * u;
  const dx = noise2D("px", u * 1.5, 0) * 10, dy = noise2D("py", 0, u * 1.5) * 8;
  return <AbsoluteFill><Img src={staticFile(p.src)} style={{ width: W, height: H, transform: `translate(${dx}px, ${dy}px) scale(${z})`, filter: p.css || undefined }} /></AbsoluteFill>;
};

// A clip placed by keys: anchor (ax, ay) of the source (normalised) lands on (x, y) of the frame (normalised), scale z
// over the "fill height" base scale. alpha=true clips are the separated subject (VP9 alpha WebM).
const Clip = ({ c, W, H }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig(); const t = c.at + frame / fps;
  const z = lerpKeys(c.keys, t, "z", 1), x = lerpKeys(c.keys, t, "x", 0.5), y = lerpKeys(c.keys, t, "y", 0.5);
  const base = c.alpha ? H / c.sh : Math.max(H / c.sh, W / c.sw);
  const vw = c.sw * base * z, vh = c.sh * base * z;
  let left = x * W - (c.ax ?? 0.5) * vw, top = y * H - (c.ay ?? 0.5) * vh;
  if (!c.alpha) { left = Math.min(0, Math.max(W - vw, left)); top = Math.min(0, Math.max(H - vh, top)); }
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {c.seq ? <Img src={staticFile(`${c.seq}/${String(Math.min(Math.round(c.out * fps) - 1, Math.round(c.in * fps) + frame)).padStart(6, "0")}.webp`)}
        style={{ position: "absolute", left, top, width: vw, height: vh, filter: c.css || undefined }} /> :
      <OffthreadVideo src={staticFile(c.src)} transparent={!!c.alpha} startFrom={Math.round(c.in * fps)} endAt={Math.round(c.out * fps)} muted
        style={{ position: "absolute", left, top, width: vw, height: vh, filter: c.css || undefined }} />}
    </AbsoluteFill>
  );
};

// real light-leak / flare footage over the picture (screen blend), faded in and out
const Overlay = ({ o, W, H }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig(); const t = frame / fps, f = Math.min(0.3, o.d / 3);
  const k = interpolate(t, [0, f, o.d - f, o.d], [0, 1, 1, 0], { ...clamp, easing: Easing.inOut(Easing.quad) });
  return <AbsoluteFill style={{ mixBlendMode: o.blend || "screen", opacity: k * (o.opacity ?? 0.8) }}>
    <OffthreadVideo src={staticFile(o.src)} startFrom={Math.round((o.in || 0) * fps)} muted style={{ width: W, height: H, objectFit: "cover" }} />
  </AbsoluteFill>;
};

const BottomFade = ({ b }) => b ? <AbsoluteFill style={{ background: `linear-gradient(to top, ${b.rgb} 0%, ${b.rgb} ${Math.round(b.solid * 100)}%, transparent ${Math.round(b.h * 100)}%)` }} /> : null;

const Look = ({ L, frame }) => {
  if (!L) return null;
  const g = L.grade || {}, temp = g.temperature || 0, tint = g.tint || 0;
  const wash = temp || tint ? `rgb(${Math.round(128 + 127 * Math.max(0, temp) + 40 * tint)}, ${Math.round(128 - 60 * tint)}, ${Math.round(128 + 127 * Math.max(0, -temp) + 40 * tint)})` : null;
  const rnd = (n) => ((Math.sin(frame * 12.9898 + n * 78.233) * 43758.5453) % 1 + 1) % 1;
  return (<>
    {wash && <AbsoluteFill style={{ background: wash, mixBlendMode: "soft-light", opacity: Math.min(1, 1.6 * Math.abs(temp) + 1.2 * Math.abs(tint)) }} />}
    {L.vignette > 0 && <AbsoluteFill style={{ background: `radial-gradient(ellipse 80% 64% at 50% 46%, transparent ${Math.round(60 - 20 * L.vignette)}%, rgba(0,0,0,${Math.min(0.92, 1.4 * L.vignette)}) 100%)` }} />}
    {L.grain > 0 && <AbsoluteFill style={{ opacity: Math.min(0.5, L.grain * 4), mixBlendMode: "overlay",
      background: `repeating-radial-gradient(circle at ${rnd(1) * 100}% ${rnd(2) * 100}%, rgba(255,255,255,0.18) 0 1px, rgba(0,0,0,0.18) 1px 2px)` }} />}
  </>);
};
const pictureFilter = (L) => {
  if (!L) return undefined; const g = L.grade || {};
  return `brightness(${Math.pow(2, g.exposure || 0)}) contrast(${g.contrast ?? 1}) saturate(${(g.saturation ?? 1)})`;
};

// ---------- transition fx (all CSS/SVG: fast on CPU-only machines) ----------
const fxK = (fx, t) => interpolate(t, [fx.t - fx.d / 2, fx.t, fx.t + fx.d / 2], [0, 1, 0], { ...clamp, easing: Easing.inOut(Easing.quad) });

// whip pan: picture slides out/in around the cut with a horizontal motion blur that follows the speed
const whipState = (fxs, t, W) => {
  let dx = 0, blur = 0;
  for (const f of fxs) {
    if (f.kind !== "whip" || t < f.t - f.d / 2 || t > f.t + f.d / 2) continue;
    const dir = f.dir ?? 1, half = f.d / 2;
    if (t < f.t) { const u = Easing.in(Easing.cubic)((t - (f.t - half)) / half); dx = -dir * u * W * 0.55; blur = u * 90; }
    else { const u = Easing.out(Easing.cubic)((t - f.t) / half); dx = dir * (1 - u) * W * 0.55; blur = (1 - u) * 90; }
  }
  return { dx, blur };
};
const chromaAmt = (fxs, t) => fxs.reduce((m, f) => (f.kind === "chroma" || f.kind === "whip") ? Math.max(m, fxK(f, t) * (f.amount ?? (f.kind === "whip" ? 10 : 14))) : m, 0);

const SvgDefs = ({ blur, ca }) => (
  <svg width="0" height="0" style={{ position: "absolute" }}>
    <defs>
      <filter id="whipblur" x="-20%" y="0" width="140%" height="100%"><feGaussianBlur stdDeviation={`${blur.toFixed(1)} 0`} /></filter>
      <filter id="chroma" x="-5%" y="-5%" width="110%" height="110%" colorInterpolationFilters="sRGB">
        <feColorMatrix in="SourceGraphic" type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="r" />
        <feOffset in="r" dx={ca.toFixed(1)} dy="0" result="r2" />
        <feColorMatrix in="SourceGraphic" type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0" result="g" />
        <feColorMatrix in="SourceGraphic" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0" result="b" />
        <feOffset in="b" dx={(-ca).toFixed(1)} dy="0" result="b2" />
        <feBlend in="r2" in2="g" mode="screen" result="rg" /><feBlend in="rg" in2="b2" mode="screen" />
      </filter>
    </defs>
  </svg>
);

const Leak = ({ f, t, W, H }) => {
  const k = fxK(f, t); if (k <= 0.001) return null;
  const s = f.seed ?? 1, u = (t - (f.t - f.d / 2)) / f.d;
  const x1 = 20 + 60 * u + 15 * noise2D("lx" + s, u, 0), y1 = 15 + 30 * noise2D("ly" + s, 0, u);
  const [r, g, b] = f.rgb || [255, 150, 60];
  return <AbsoluteFill style={{ mixBlendMode: "screen", opacity: k * (f.amount ?? 0.85),
    background: `radial-gradient(45% 38% at ${x1}% ${y1}%, rgba(${r},${g},${b},0.95) 0%, rgba(${r},${Math.round(g * 0.6)},${Math.round(b * 0.4)},0.45) 40%, transparent 75%),
      radial-gradient(40% 30% at ${100 - x1}% ${70 - y1 / 2}%, rgba(255,230,190,0.55) 0%, transparent 70%)` }} />;
};
const Burn = ({ f, t }) => {
  const k = fxK(f, t); if (k <= 0.001) return null;
  const s = f.seed ?? 2, cx = 30 + 40 * (0.5 + 0.5 * noise2D("bx" + s, 0, 0)), cy = 25 + 50 * (0.5 + 0.5 * noise2D("by" + s, 1, 0));
  const rad = 20 + 70 * k;
  return <AbsoluteFill style={{ mixBlendMode: "screen",
    background: `radial-gradient(${rad}% ${rad * 0.8}% at ${cx}% ${cy}%, rgba(255,252,240,${k}) 0%, rgba(255,190,90,${0.9 * k}) 35%, rgba(200,60,10,${0.6 * k}) 60%, transparent 82%)` }} />;
};
const Flash = ({ f, t }) => { const k = fxK(f, t); return k > 0.001 ? <AbsoluteFill style={{ background: "#fff", opacity: k * (f.amount ?? 0.7) }} /> : null; };

// ---------- type ----------
const TypeItem = ({ it, dir }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig(); const t = frame / fps, d = it.e - it.s;
  const inD = Math.min(0.45, d * 0.35), outD = Math.min(0.3, d * 0.25);
  const k = interpolate(t, [0, inD], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  const o = interpolate(t, [d - outD, d], [1, 0], clamp);
  let transform = "", clip;
  const a = it.anim || "rise";
  if (a === "rise") transform = `translateY(${(1 - k) * 40}px)`;
  if (a === "slide") transform = `translateX(${(1 - k) * (it.align === "left" ? -60 : 60)}px)`;
  if (a === "scale") transform = `scale(${0.86 + 0.14 * k})`;
  if (a === "mask") clip = `inset(0 0 ${Math.round((1 - k) * 100)}% 0)`;
  const opacity = (a === "mask" ? 1 : k) * o;
  return (
    <div dir={dir} style={{ position: "absolute", left: it.x, top: it.y, width: it.w, textAlign: it.align || "right", opacity, transform, clipPath: clip,
      transformOrigin: it.align === "left" ? "0% 50%" : it.align === "center" ? "50% 50%" : "100% 50%",
      fontFamily: `"${it.font}", "Noto Sans Hebrew", sans-serif`, fontSize: it.size, fontWeight: it.weight || 400, lineHeight: it.line_height || 1.05,
      color: it.color || "#F4EFE6", letterSpacing: it.tracking ? `${it.tracking}em` : undefined, textShadow: it.shadow ?? "0 6px 28px rgba(0,0,0,0.55)",
      whiteSpace: "pre-line" }}>
      {(it.lines || [it.text]).map((ln, i) => <div key={i} style={it.accent_line === i ? { color: it.accent } : undefined}>{ln}</div>)}
    </div>
  );
};

export const Studio = ({ timeline: tl }) => {
  useFonts(tl.fonts);
  const frame = useCurrentFrame(); const { fps } = useVideoConfig(); const t = frame / fps;
  const W = tl.width, H = tl.height, dir = tl.lang === "he" ? "rtl" : "ltr", fxs = tl.fx || [];
  const { dx, blur } = whipState(fxs, t, W); const ca = chromaAmt(fxs, t);
  const filters = [blur > 0.5 ? "url(#whipblur)" : "", ca > 0.4 ? "url(#chroma)" : "", pictureFilter(tl.look) || ""].filter(Boolean).join(" ");
  const seq = (o, i, key, el) => <Sequence key={key + i} from={Math.round(o.s * fps)} durationInFrames={Math.max(1, Math.round((o.e - o.s) * fps))}>{el}</Sequence>;
  return (
    <AbsoluteFill style={{ background: tl.ground || "#0b0907" }}>
      <SvgDefs blur={blur} ca={ca} />
      <AbsoluteFill style={{ transform: `translateX(${dx}px)`, filter: filters || undefined }}>
        {tl.plate && <Plate p={tl.plate} W={W} H={H} />}
        {(tl.type || []).filter((x) => x.layer === "depth").map((it, i) => seq(it, i, "d", <TypeItem it={it} dir={dir} />))}
        {(tl.clips || []).map((c, i) => (
          <Sequence key={"c" + i} from={Math.round(c.at * fps)} durationInFrames={Math.max(1, Math.round((c.out - c.in) * fps))}><Clip c={c} W={W} H={H} /></Sequence>))}
        <BottomFade b={tl.bottom_fade} />
      </AbsoluteFill>
      <Look L={tl.look} frame={frame} />
      {(tl.overlays || []).map((o, i) => (
        <Sequence key={"o" + i} from={Math.round(o.at * fps)} durationInFrames={Math.max(1, Math.round(o.d * fps))} layout="none"><Overlay o={o} W={W} H={H} /></Sequence>))}
      {(tl.type || []).filter((x) => x.layer !== "depth").map((it, i) => seq(it, i, "f", <TypeItem it={it} dir={dir} />))}
      {fxs.filter((f) => f.kind === "leak").map((f, i) => <Leak key={"l" + i} f={f} t={t} W={W} H={H} />)}
      {fxs.filter((f) => f.kind === "burn").map((f, i) => <Burn key={"b" + i} f={f} t={t} />)}
      {fxs.filter((f) => f.kind === "flash").map((f, i) => <Flash key={"x" + i} f={f} t={t} />)}
      {tl.audio && <Audio src={staticFile(tl.audio.src)} />}
    </AbsoluteFill>
  );
};
