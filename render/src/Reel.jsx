import React from "react";
import { AbsoluteFill, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig, interpolate, Easing, Audio } from "remotion";
import { noise2D } from "@remotion/noise";

// Reel v2: every look comes from timeline.tokens (resolved from a design language). Primitives:
// clip (tracked reframe + punch-ins), captions (phrase / karaoke variants), title (hook / chapter), scrim.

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

const Clip = ({ clip, W, H }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig();
  const t = frame / fps; // seconds since clip start (output time)
  let zoom = lerpKeys(clip.reframe?.keys, t, "zoom", 1);
  for (const p of clip.punch || []) { // punch-in: quick ease to amount, hold, ease out
    const k = interpolate(t, [p.t, p.t + 0.18, p.t + p.d - 0.25, p.t + p.d], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
    zoom *= 1 + (p.amount - 1) * k;
  }
  const cx = lerpKeys(clip.reframe?.keys, t, "cx", 0.5), cy = lerpKeys(clip.reframe?.keys, t, "cy", 0.5);
  const fit = clip.reframe?.mode === "fit";
  const scale = (fit ? W / clip.sw : Math.max(H / clip.sh, W / clip.sw)) * zoom;
  const vw = clip.sw * scale, vh = clip.sh * scale;
  let left = W / 2 - cx * vw, top = H / 2 - cy * vh;
  if (!fit) { left = Math.min(0, Math.max(W - vw, left)); top = Math.min(0, Math.max(H - vh, top)); } else { left = 0; top = clip.reframe?.top ?? (H - vh) / 2; }
  return (
    <AbsoluteFill style={{ overflow: "hidden", background: "#000" }}>
      <OffthreadVideo src={staticFile(clip.src)} startFrom={Math.round(clip.in * fps)} endAt={Math.round(clip.out * fps)}
        volume={clip.volume ?? 1} style={{ position: "absolute", left, top, width: vw, height: vh }} />
    </AbsoluteFill>
  );
};

const Scrim = ({ T }) => T.color.scrim === "soft-bottom-gradient" ? (
  <AbsoluteFill style={{ background: "linear-gradient(to top, rgba(0,0,0,0.55) 0%, rgba(0,0,0,0.28) 28%, rgba(0,0,0,0) 48%)" }} />
) : null;

const fontStack = (ty) => `"${ty.family}"${ty.latin_family ? `, "${ty.latin_family}"` : ""}, "Noto Sans Hebrew", sans-serif`;

const Caption = ({ cap, T, W, dir }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig();
  const t = cap.s + frame / fps; // absolute output time
  const ty = T.type.caption, M = T.motion, C = T.caption;
  const d = Math.max(0.1, cap.e - cap.s);
  const ease = bez(M.easing), enter = Math.min(M.enter_ms / 1000, d * 0.4), exit = Math.min(M.exit_ms / 1000, d * 0.3);
  const a = interpolate(t, [cap.s, cap.s + enter, cap.e - exit, cap.e + 0.001], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease });
  const rise = (1 - a) * (M.rise_px || 0);
  const sc = M.scale_from && M.scale_from !== 1 ? interpolate(t, [cap.s, cap.s + enter], [M.scale_from, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease }) : 1;
  const lines = [];
  for (let i = 0; i < cap.words.length; i += ty.max_words_per_line) lines.push(cap.words.slice(i, i + ty.max_words_per_line));
  const shadow = T.color.scrim === "text-shadow" ? "0 3px 14px rgba(0,0,0,0.6), 0 0 2px rgba(0,0,0,0.8)" : "0 2px 8px rgba(0,0,0,0.35)";
  return (
    <div dir={dir} style={{ position: "absolute", left: T.safe.side, right: T.safe.side, top: C.y, transform: `translateY(${rise - ty.size * ty.line_height * lines.length / 2}px) scale(${sc})`,
      opacity: a, textAlign: "center", fontFamily: fontStack(ty), fontWeight: ty.weight, fontSize: ty.size, lineHeight: ty.line_height, color: T.color.text, textShadow: shadow }}>
      {lines.map((ln, li) => (
        <div key={li}>{ln.map((w, wi) => {
          const active = C.highlight !== "none" && t >= w.s && t < w.e + 0.05;
          const spoken = t >= w.s;
          let style = {};
          if (C.highlight === "opacity") style = { opacity: spoken ? 1 : C.inactive_opacity };
          if (C.highlight === "accent-fill" && active) style = { color: T.color.accent };
          if (C.highlight === "accent-underline") style = { opacity: spoken ? 1 : C.inactive_opacity, boxShadow: active ? `inset 0 -0.12em 0 ${T.color.accent}` : "none" };
          return <span key={wi} style={style}>{w.w}{wi < ln.length - 1 ? " " : ""}</span>;
        })}</div>
      ))}
    </div>
  );
};

const Title = ({ title, T, dir }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig();
  const t = frame / fps, d = title.e - title.s;
  const ty = T.type.title, M = T.motion, ease = bez(M.easing);
  const en = Math.min(M.enter_ms / 1000, d * 0.4), ex = Math.min(M.exit_ms / 1000, d * 0.3);
  const a = interpolate(t, [0, en, d - ex, d + 0.001], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease });
  const underline = T.color.accent_policy === "hook-underline-only" && title.role === "hook";
  const u = interpolate(t, [0.15, 0.55], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease });
  return (
    <div dir={dir} style={{ position: "absolute", left: T.safe.side, right: T.safe.side, top: T.safe.top + 40, opacity: a,
      transform: `translateY(${(1 - a) * (M.rise_px || 0) * 2}px)`, textAlign: "center", fontFamily: fontStack(ty), fontWeight: ty.weight,
      fontSize: ty.size, lineHeight: ty.line_height, color: T.color.text, textShadow: "0 3px 18px rgba(0,0,0,0.55)", textWrap: "balance" }}>
      <span style={{ backgroundImage: underline ? `linear-gradient(${T.color.accent}, ${T.color.accent})` : "none", backgroundRepeat: "no-repeat",
        backgroundSize: `${u * 100}% 0.09em`, backgroundPosition: dir === "rtl" ? "right 92%" : "left 92%", paddingBottom: "0.06em" }}>{title.text}</span>
    </div>
  );
};

// Audio-only sources (podcasts): a designed plate instead of footage. Two soft light fields drift slowly
// (noise-driven, so it never loops visibly) over a deep ground tinted by the accent; a level meter breathes with the voice.
const Plate = ({ tl, T }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig(); const t = frame / fps;
  const W = tl.width, H = tl.height, a = T.color.accent;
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
  const { fps } = useVideoConfig(); const T = tl.tokens; const W = tl.width, H = tl.height; const dir = tl.lang === "he" ? "rtl" : "ltr";
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {tl.background && <Plate tl={tl} T={T} />}
      {tl.audio && <Audio src={staticFile(tl.audio.src)} startFrom={Math.round(tl.audio.in * fps)} endAt={Math.round(tl.audio.out * fps)} />}
      {(tl.clips || []).map((c, i) => (
        <Sequence key={"c" + i} from={Math.round(c.at * fps)} durationInFrames={Math.max(1, Math.round((c.out - c.in) * fps))}><Clip clip={c} W={W} H={H} /></Sequence>
      ))}
      {!tl.background && <Scrim T={T} />}
      {(tl.captions || []).map((c, i) => (
        <Sequence key={"k" + i} from={Math.round(c.s * fps)} durationInFrames={Math.max(1, Math.round((c.e - c.s) * fps))}><Caption cap={c} T={T} W={W} dir={dir} /></Sequence>
      ))}
      {(tl.titles || []).map((t, i) => (
        <Sequence key={"t" + i} from={Math.round(t.s * fps)} durationInFrames={Math.max(1, Math.round((t.e - t.s) * fps))}><Title title={t} T={T} dir={dir} /></Sequence>
      ))}
      {tl.music && <Audio src={staticFile(tl.music.src)} volume={tl.music.volume ?? 0.1} />}
    </AbsoluteFill>
  );
};
