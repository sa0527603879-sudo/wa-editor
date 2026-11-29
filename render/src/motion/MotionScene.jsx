import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { motionPose } from "./spec.mjs";

// Full-frame explanatory cutaway. Source video/audio stays mounted under this opaque layer.
// Text uses project fonts and direction; all geometry is restricted to a central canvas.
// Existing captions render above the cutaway.
export const MotionScene = ({ scene, T, dir }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;
  const palette = {text:T.color.text, accent:T.color.accent, muted:T.color.text, ink:"#121416"}; // ink: dark text on filled accent shapes
  const ground = scene.background === "ground" ? (T.look?.ground || "#101215") : "#101215";
  return <AbsoluteFill style={{background:ground, overflow:"hidden"}}>
    <div style={{position:"absolute",left:"7%",top:"12%",width:"86%",height:"58%",overflow:"hidden"}}>
      {scene.layers.map((layer,i)=>{
        const p=motionPose(layer,t);
        if(!p.visible) return null;
        const color=palette[layer.color];
        const box={position:"absolute",left:(layer.x*100)+"%",top:(layer.y*100)+"%",width:(layer.w*100)+"%",height:(layer.h*100)+"%",
          opacity:p.opacity*(layer.color==="muted"?0.55:1),transform:"translateY("+p.y+"px) scale("+p.scale+")",boxSizing:"border-box",overflow:"hidden"};
        if(layer.kind==="text"){
          const ty=T.type[layer.role] || T.type.caption;
          const family=[ty.family,ty.latin_family].filter(Boolean).map(f=>JSON.stringify(f)).join(", ");
          return <div key={i} dir={dir} style={{...box,color,fontFamily:family+", sans-serif",fontSize:layer.size*width,fontWeight:ty.weight,
            lineHeight:1.15,textAlign:layer.align,display:"flex",flexDirection:"column",justifyContent:"center",overflowWrap:"anywhere"}}>
            <span style={{unicodeBidi:"plaintext"}}>{layer.text}</span>
          </div>;
        }
        if(layer.kind==="line"){ // runs along the box's long axis (canvas is 86% x 58% of the frame); draws on as it enters
          const vertical = layer.h*0.58*height > layer.w*0.86*width; const k = p.opacity>0 ? Math.min(1, p.opacity/(layer.opacity??1)) : 0;
          return <div key={i} style={{...box,opacity:1,transform:"none"}}><svg width="100%" height="100%" viewBox="0 0 100 100" preserveAspectRatio="none">
            {vertical ? <line x1="50" y1="0" x2="50" y2={100*k} stroke={color} strokeWidth="3" vectorEffect="non-scaling-stroke"/>
                      : <line x1="0" y1="50" x2={100*k} y2="50" stroke={color} strokeWidth="3" vectorEffect="non-scaling-stroke"/>}
          </svg></div>;
        }
        return <div key={i} style={{...box,borderRadius:layer.kind==="circle"?"50%":Math.round(width*.008),
          background:layer.outline?"transparent":color,border:layer.outline?"3px solid "+color:undefined}}/>;
      })}
    </div>
  </AbsoluteFill>;
};
