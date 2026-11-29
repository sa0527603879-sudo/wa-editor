import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { ONDA } from "../onda.generated.js";

// One onda component over a real frame, Hebrew text, our fonts. `bg` = image in public/lab.
export const OndaLab = ({ name, props, bg, dir }) => {
  const { C, schema } = ONDA[name];
  const parsed = schema.parse({ kind: name, ...props });
  return (
    <AbsoluteFill style={{ background: "#0E1012", fontFamily: "Heebo" }}>
      {bg && <Img src={staticFile(bg)} style={{ width: "100%", height: "100%", objectFit: "cover", opacity: 0.55 }} />}
      <AbsoluteFill dir={dir || "rtl"}><C {...parsed} /></AbsoluteFill>
    </AbsoluteFill>
  );
};
