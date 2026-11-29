import React from "react";
import { Composition, registerRoot } from "remotion";
import { Timeline } from "./Timeline.jsx";

const Root = () => (
  <Composition
    id="Timeline"
    component={Timeline}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={30}
    defaultProps={{ timeline: null }}
    calculateMetadata={({ props }) => {
      const t = props.timeline;
      return { durationInFrames: Math.round(t.duration * t.fps), fps: t.fps, width: t.width, height: t.height };
    }}
  />
);
registerRoot(Root);
