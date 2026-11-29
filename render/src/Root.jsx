import React from "react";
import { Composition, registerRoot } from "remotion";
import "./fonts.generated.js";
import { FontCard } from "./FontCard.jsx";
import { Reel } from "./Reel.jsx";

const Root = () => (
  <>
    <Composition id="FontCard" component={FontCard} width={1080} height={1350} fps={30} durationInFrames={1}
      defaultProps={{ font: null }} />
    <Composition id="Reel" component={Reel} width={1080} height={1920} fps={30} durationInFrames={30}
      defaultProps={{ timeline: null }}
      calculateMetadata={({ props }) => ({ durationInFrames: Math.round(props.timeline.duration * props.timeline.fps),
        fps: props.timeline.fps, width: props.timeline.width, height: props.timeline.height })} />
  </>
);
registerRoot(Root);
