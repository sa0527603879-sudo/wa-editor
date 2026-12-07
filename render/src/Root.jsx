import React from "react";
import { Composition, registerRoot } from "remotion";
import "./fonts.generated.js";
import { FontCard } from "./FontCard.jsx";
import { Reel } from "./Reel.jsx";
import { Studio } from "./Studio.jsx";
import { TransitionLab } from "./lab/TransitionLab.jsx";
import { FxLab, GlLab } from "./lab/FxLab.jsx";
import { OndaLab } from "./lab/OndaLab.jsx";

const Root = () => (
  <>
    <Composition id="FontCard" component={FontCard} width={1080} height={1350} fps={30} durationInFrames={1}
      defaultProps={{ font: null }} />
    <Composition id="Reel" component={Reel} width={1080} height={1920} fps={30} durationInFrames={30}
      defaultProps={{ timeline: null }}
      calculateMetadata={({ props }) => ({ durationInFrames: Math.round(props.timeline.duration * props.timeline.fps),
        fps: props.timeline.fps, width: props.timeline.width, height: props.timeline.height })} />
    <Composition id="Studio" component={Studio} width={1080} height={1920} fps={30} durationInFrames={30}
      defaultProps={{ timeline: null }}
      calculateMetadata={({ props }) => ({ durationInFrames: Math.round(props.timeline.duration * props.timeline.fps),
        fps: props.timeline.fps, width: props.timeline.width, height: props.timeline.height })} />
    <Composition id="TransitionLab" component={TransitionLab} width={540} height={960} fps={30} durationInFrames={40} defaultProps={{ kind: "fade" }} />
    <Composition id="FxLab" component={FxLab} width={540} height={720} fps={30} durationInFrames={30} defaultProps={{ effect: "glow", params: {} }} />
    <Composition id="GlLab" component={GlLab} width={540} height={720} fps={30} durationInFrames={40} defaultProps={{ name: "CrossWarp" }} />
    <Composition id="OndaLab" component={OndaLab} width={1080} height={1920} fps={30} durationInFrames={90} defaultProps={{ name: "highlight", props: {}, bg: null }} />
  </>
);
registerRoot(Root);
