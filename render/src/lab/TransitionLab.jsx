import React from "react";
import { AbsoluteFill } from "remotion";
import { TransitionSeries, linearTiming } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { crosswarp } from "@remotion/transitions/crosswarp";
import { zoomBlur } from "@remotion/transitions/zoom-blur";
import { filmBurn } from "@remotion/transitions/film-burn";
import { cube } from "@remotion/transitions/cube";

const P = { fade, crosswarp, zoomBlur, filmBurn, cube };
const Card = ({ bg, label }) => (
  <AbsoluteFill style={{ background: bg, color: "#fff", fontFamily: "Inter", fontWeight: 800, fontSize: 120, alignItems: "center", justifyContent: "center" }}>{label}</AbsoluteFill>
);
export const TransitionLab = ({ kind }) => (
  <TransitionSeries>
    <TransitionSeries.Sequence durationInFrames={30}><Card bg="linear-gradient(135deg,#1b3a4b,#3a7ca5)" label="A" /></TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={P[kind]({})} timing={linearTiming({ durationInFrames: 20 })} />
    <TransitionSeries.Sequence durationInFrames={30}><Card bg="linear-gradient(135deg,#6b2737,#e08e45)" label="B" /></TransitionSeries.Sequence>
  </TransitionSeries>
);
