import React from "react";
import { Composition, registerRoot } from "remotion";
import "./fonts.generated.js";
import { FontCard } from "./FontCard.jsx";

const Root = () => (
  <>
    <Composition id="FontCard" component={FontCard} width={1080} height={1350} fps={30} durationInFrames={1}
      defaultProps={{ font: null }} />
  </>
);
registerRoot(Root);
