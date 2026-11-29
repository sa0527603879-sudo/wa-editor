import React from "react";
import { AbsoluteFill, Sequence, OffthreadVideo, Audio, useCurrentFrame, useVideoConfig, staticFile, Img } from "remotion";
import { val } from "./kf.js";

// ---- masks / clip paths (animated by `p` 0..1) ----
const star = (p, n = 5) => {
  const pts = []; const R = 150 * p + 0.01, r = R * 0.45;
  for (let i = 0; i < n * 2; i++) {
    const a = (Math.PI * i) / n - Math.PI / 2, rad = i % 2 ? r : R;
    pts.push(`${50 + Math.cos(a) * rad * 0.7}% ${50 + Math.sin(a) * rad * 0.4}%`);
  }
  return `polygon(${pts.join(",")})`;
};
const maskPath = (m, p) => {
  if (!m) return undefined;
  if (m.type === "star") return star(p);
  if (m.type === "circle") return `circle(${p * 75}% at 50% 50%)`;
  if (m.type === "slash") { const x = p * 140 - 20; return `polygon(0 0, ${x + 20}% 0, ${x - 20}% 100%, 0 100%)`; }
  if (m.type === "wipe") return `inset(0 ${(1 - p) * 100}% 0 0)`;
  return undefined;
};

const gradeFilter = (g) => !g ? "" :
  `brightness(${g.brightness ?? 1}) contrast(${g.contrast ?? 1}) saturate(${g.saturate ?? 1}) sepia(${g.sepia ?? 0}) hue-rotate(${g.hue ?? 0}deg)`;

const Layer = ({ L, W, H, fps }) => {
  const f = useCurrentFrame(); const t = f / fps; // t relative to layer start (inside Sequence)
  const dur = L.end - L.start;
  const x = val(L.x, t, 0), y = val(L.y, t, 0), s = val(L.scale, t, 1), rot = val(L.rotate, t, 0), op = val(L.opacity, t, 1), blur = val(L.blur, t, 0);
  const mp = L.mask ? val(L.mask.p, t, 1) : 1;
  const style = {
    position: "absolute", left: 0, top: 0, width: L.w ? L.w : W, height: L.h ? L.h : H,
    transform: `translate(${x}px, ${y}px) scale(${s}) rotate(${rot}deg)`, opacity: op,
    filter: [blur ? `blur(${blur}px)` : "", gradeFilter(L.grade)].join(" ").trim() || undefined,
    clipPath: maskPath(L.mask, mp), overflow: "hidden", mixBlendMode: L.blend || undefined,
    left: L.px ?? 0, top: L.py ?? 0,
  };
  if (L.mask && (L.mask.type === "slats" || L.mask.type === "hslats")) { // opens N slats; p>=1 is fully visible
    const n = L.mask.n || 8, pitch = (L.mask.type === "slats" ? W : H) / n, w = Math.min(1, mp) * pitch + (mp >= 1 ? 2 : 0);
    const g = `repeating-linear-gradient(${L.mask.type === "slats" ? "90deg" : "180deg"}, #000 0px, #000 ${w}px, transparent ${w}px, transparent ${pitch}px)`;
    style.WebkitMaskImage = g; style.maskImage = g; style.clipPath = undefined;
  }
  if (L.type === "video") {
    return (<div style={style}><OffthreadVideo src={staticFile(L.src)} startFrom={Math.round((L.srcStart || 0) * fps)} muted={L.muted !== false}
      style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: L.focus || "50% 50%", transform: L.flip ? "scaleX(-1)" : undefined }} /></div>);
  }
  if (L.type === "collage") { // tiles of the same source at different offsets
    const n = L.cols * L.rows, tw = W / L.cols, th = H / L.rows;
    return (<div style={{ ...style, width: W, height: H }}>{Array.from({ length: n }).map((_, i) => {
      const cx = i % L.cols, cy = Math.floor(i / L.cols);
      return (<div key={i} style={{ position: "absolute", left: cx * tw, top: cy * th, width: tw - 4, height: th - 4, overflow: "hidden" }}>
        <OffthreadVideo src={staticFile(L.src)} startFrom={Math.round(((L.srcStart || 0) + (L.offsets?.[i] ?? 0)) * fps)} muted
          style={{ width: "100%", height: "100%", objectFit: "cover", transform: `scale(${L.zooms?.[i] ?? 1.2}) ${L.mirror && i % 2 ? "scaleX(-1)" : ""}` }} /></div>); })}</div>);
  }
  if (L.type === "color") return <div style={{ ...style, background: L.color }} />;
  if (L.type === "shape") return <div style={{ ...style, background: L.color, borderRadius: L.radius || 0, width: L.w, height: L.h }} />;
  if (L.type === "text") return <TextLayer L={L} W={W} H={H} t={t} style={style} />;
  if (L.type === "image") return <div style={style}><Img src={staticFile(L.src)} style={{ width: "100%", height: "100%", objectFit: "contain" }} /></div>;
  return null;
};

// Animated Hebrew typography: word by word, per-word spring-ish entrance, optional highlight word
const TextLayer = ({ L, W, H, t, style }) => {
  const words = L.text.split(/\s+/);
  const stag = L.stagger ?? 0.12, d = L.wordDur ?? 0.35;
  const base = { ...style, left: 0, top: L.top ?? H * 0.62, width: W, height: "auto", overflow: "visible", display: "flex", flexWrap: "wrap",
    justifyContent: "center", direction: L.rtl === false ? "ltr" : "rtl", gap: L.gap ?? 18, padding: "0 60px", boxSizing: "border-box" };
  return (<div style={base}>{words.map((w, i) => {
    const p = Math.min(1, Math.max(0, (t - i * stag) / d));
    const e = 1 + 2.70158 * Math.pow(p - 1, 3) + 1.70158 * Math.pow(p - 1, 2);
    const hl = (L.highlight || []).includes(w);
    return (<span key={i} style={{ fontFamily: "Rubik", fontWeight: L.weight ?? 800, fontSize: L.size ?? 96, lineHeight: 1.1,
      color: hl ? (L.hlColor || "#FFD400") : (L.color || "#fff"), opacity: p, transform: `translateY(${(1 - e) * 60}px) scale(${0.6 + 0.4 * e})`,
      textShadow: L.shadow === false ? "none" : "0 4px 24px rgba(0,0,0,.55)", WebkitTextStroke: L.stroke ? `${L.stroke}px #000` : undefined,
      letterSpacing: L.tracking ?? 0, display: "inline-block" }}>{w}</span>); })}</div>);
};

export const Timeline = ({ timeline: T }) => {
  const { fps, width: W, height: H } = T;
  const gf = gradeFilter(T.grade);
  const f = useCurrentFrame(); const t = f / fps;
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      <style>{`@font-face{font-family:Rubik;src:url(${staticFile("Rubik.ttf")});font-weight:100 900;}`}</style>
      <AbsoluteFill style={{ filter: gf || undefined }}>
        {T.layers.map((L, i) => (
          <Sequence key={i} from={Math.round(L.start * fps)} durationInFrames={Math.max(1, Math.round((L.end - L.start) * fps))} layout="none">
            <Layer L={L} W={W} H={H} fps={fps} />
          </Sequence>))}
      </AbsoluteFill>
      {T.vignette ? <AbsoluteFill style={{ background: `radial-gradient(ellipse at center, rgba(0,0,0,0) 55%, rgba(0,0,0,${T.vignette}) 100%)` }} /> : null}
      {(T.overlays || []).map((L, i) => (
        <Sequence key={"o" + i} from={Math.round(L.start * fps)} durationInFrames={Math.max(1, Math.round((L.end - L.start) * fps))} layout="none">
          <Layer L={L} W={W} H={H} fps={fps} />
        </Sequence>))}
      {(T.audio || []).map((A, i) => (
        <Sequence key={"a" + i} from={Math.round(A.start * fps)} durationInFrames={Math.max(1, Math.round((A.end - A.start) * fps))} layout="none">
          <Audio src={staticFile(A.src)} startFrom={Math.round((A.srcStart || 0) * fps)} volume={(fr) => val(A.volume, fr / fps, 1)} />
        </Sequence>))}
    </AbsoluteFill>
  );
};
