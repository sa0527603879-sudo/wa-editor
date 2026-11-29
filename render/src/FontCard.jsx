import React, { useEffect, useState } from "react";
import { AbsoluteFill, continueRender, delayRender } from "remotion";

// Specimen card. Design: dark editorial ground, one label face (Inter) for metadata so the specimen
// face is the only voice; samples show the face in the roles the director would use it for.
const T = { bg: "#101315", panel: "#1A1F22", fg: "#F2F0EA", muted: "#8E989C", line: "#2A3135", accent: "#E8C547" };
const HE = { head: "הסיפור מתחיל כאן", cap: "זה הרגע שבו הכול השתנה", mixed: "ההשקה של Claude ב-2026 שינתה את הכללים", glyphs: "אבגדהוזחטיכלמנסעפצקרשת" };
const EN = { head: "The story starts here", cap: "This is the moment it all changed", mixed: "Launch day: 2026, version 5.5", glyphs: "AaBbGgQqRrSs&" };

export const FontCard = ({ font, partner }) => {
  const [handle] = useState(() => delayRender("fonts " + font.id));
  const s = font.hebrew ? HE : EN;
  const hw = (font.headline_weights.length ? font.headline_weights : font.weights).slice(-1)[0];
  const cw = (font.caption_weights.length ? font.caption_weights : font.weights).slice(-1)[0];
  useEffect(() => {
    const fam = `"${font.family}"`;
    Promise.all([...font.weights.map((w) => document.fonts.load(`${w} 40px ${fam}`, s.glyphs + s.mixed)),
      document.fonts.load(`600 20px "Inter"`, "Aa"),
      ...(partner ? partner.weights.map((w) => document.fonts.load(`${w} 40px "${partner.family}"`, s.mixed)) : [])]).then(() => continueRender(handle));
  }, []);
  const ff = `"${font.family}", "Noto Sans Hebrew"`;
  const label = { fontFamily: "Inter", color: T.muted, fontSize: 22, letterSpacing: 1.5, textTransform: "uppercase", fontWeight: 600 };
  const roles = Object.entries(font.roles).map(([k, v]) => `${k} ${"●".repeat(v)}${"○".repeat(3 - v)}`).join("   ");
  return (
    <AbsoluteFill style={{ background: T.bg, color: T.fg, padding: 64, gap: 34, display: "flex", flexDirection: "column" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", borderBottom: `2px solid ${T.line}`, paddingBottom: 22 }}>
        <div style={{ fontFamily: "Inter", fontSize: 44, fontWeight: 700, letterSpacing: -0.5 }}>{font.family}</div>
        <div style={label}>{font.license} · {font.category}</div>
      </div>
      <div dir={font.hebrew ? "rtl" : "ltr"} style={{ fontFamily: ff, fontWeight: hw, fontSize: font.hebrew ? 132 : 104, lineHeight: 1.05, textWrap: "balance", flexShrink: 0 }}>{s.head}</div>
      <div style={{ background: `linear-gradient(160deg, #3B4A52 0%, #23292C 55%, #4A3F36 100%)`, borderRadius: 6, height: 300, flexShrink: 0, position: "relative", overflow: "hidden" }}>
        <div style={{ ...label, position: "absolute", top: 18, left: 22, fontSize: 18 }}>caption · {cw}</div>
        <div dir={font.hebrew ? "rtl" : "ltr"} style={{ position: "absolute", bottom: 46, left: 40, right: 40, textAlign: "center", fontFamily: ff, fontWeight: cw, fontSize: font.hebrew ? 66 : 58, lineHeight: 1.15, color: "#fff", textShadow: "0 2px 12px rgba(0,0,0,.55)" }}>{s.cap}</div>
      </div>
      <div dir={font.hebrew ? "rtl" : "ltr"} style={{ fontFamily: ff, fontWeight: cw, fontSize: 46 }}>{s.mixed}</div>
      <div style={{ display: "flex", gap: font.weights.length > 7 ? 16 : 22, flexWrap: "wrap", alignItems: "baseline", flexShrink: 0 }} dir={font.hebrew ? "rtl" : "ltr"}>
        {font.weights.map((w) => (<div key={w} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
          <span style={{ fontFamily: ff, fontWeight: w, fontSize: font.weights.length > 7 ? 50 : 64 }}>{font.hebrew ? "אבג" : "Abg"}</span>
          <span style={{ ...label, fontSize: 16 }}>{w}</span></div>))}
      </div>
      {partner && (() => {
        const pf = `"${partner.family}", "Noto Sans Hebrew"`; const heb = font.hebrew && partner.hebrew;
        const pw = (partner.caption_weights.length ? partner.caption_weights : partner.weights)[0];
        return (<div style={{ borderTop: `2px solid ${T.line}`, paddingTop: 26, display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={label}>pairing · {font.family} + {partner.family}</div>
          <div dir={font.hebrew ? "rtl" : "ltr"} style={{ fontFamily: ff, fontWeight: hw, fontSize: 64, lineHeight: 1.1 }}>{font.hebrew ? "שלושה דברים ששיניתי" : "Three things I changed"}</div>
          <div dir={heb || partner.hebrew ? "rtl" : "ltr"} style={{ fontFamily: pf, fontWeight: pw, fontSize: 38, color: T.muted }}>{partner.hebrew ? "בשנה האחרונה, ומה למדתי מכל אחד מהם" : "in the last year, and what each one taught me"}</div>
        </div>);
      })()}
      <div style={{ ...label, fontSize: 19, textTransform: "none", letterSpacing: 0.5, color: T.fg }}>{font.voice.join(" · ")}</div>
      <div style={{ marginTop: "auto", display: "flex", justifyContent: "space-between", ...label, fontSize: 19, textTransform: "none", letterSpacing: 0.5 }}>
        <span>{roles}</span><span>slop risk: {font.slop_risk}</span>
      </div>
    </AbsoluteFill>
  );
};
