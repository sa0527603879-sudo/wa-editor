import React from "react";
import { AbsoluteFill, HtmlInCanvas, Img, staticFile, useCurrentFrame } from "remotion";
import { TransitionSeries, linearTiming, makeHtmlInCanvasPresentation } from "@remotion/transitions";
import glTransitions from "gl-transitions";
import { FX } from "../fx.generated.js";

// One effect from @remotion/effects on a real frame (default params unless given), with a caption so text is covered too.
const Scene = ({ src }) => (
  <AbsoluteFill style={{ background: "#000" }}>
    <Img src={staticFile(src)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
    <div dir="rtl" style={{ position: "absolute", left: 30, right: 30, bottom: 70, textAlign: "center", color: "#fff", fontFamily: "Heebo", fontWeight: 800, fontSize: 44, textShadow: "0 2px 10px rgba(0,0,0,.5)" }}>זה הרגע שבו הכול השתנה</div>
  </AbsoluteFill>
);

export const FxLab = ({ effect, params }) => {
  const f = FX[effect];
  return (
    <HtmlInCanvas width={540} height={720} effects={[f.fn(params || {})]}>
      <Scene src="lab/a.jpg" />
    </HtmlInCanvas>
  );
};

// Generic adapter: any gl-transitions.com shader (MIT/BSD) as a Remotion presentation.
const VERT = `#version 300 es
in vec2 a_pos; out vec2 v_uv;
void main(){ v_uv = vec2(a_pos.x*0.5+0.5, a_pos.y*0.5+0.5); gl_Position = vec4(a_pos,0.0,1.0); }`;
const frag = (t) => `#version 300 es
precision highp float;
uniform sampler2D u_from; uniform sampler2D u_to; uniform float progress; uniform float ratio;
in vec2 v_uv; out vec4 outColor;
#define texture2D texture
vec4 getFromColor(vec2 uv){ return texture(u_from, vec2(uv.x, 1.0-uv.y)); }
vec4 getToColor(vec2 uv){ return texture(u_to, vec2(uv.x, 1.0-uv.y)); }
${Object.entries(t.paramsTypes || {}).map(([k, ty]) => `uniform ${ty} ${k};`).join("\n")}
${t.glsl.replace(/uniform\s+\w+\s+\w+\s*;?\s*(\/\/[^\n]*)?\n/g, (m) => (/^\s*uniform/.test(m) ? "" : m))}
void main(){ outColor = transition(v_uv); }`;

const setUniform = (gl, prog, name, type, v) => {
  const loc = gl.getUniformLocation(prog, name); if (!loc || v === undefined || v === null) return;
  if (type === "float") gl.uniform1f(loc, v); else if (type === "int") gl.uniform1i(loc, v); else if (type === "bool") gl.uniform1i(loc, v ? 1 : 0);
  else if (type === "vec2") gl.uniform2fv(loc, v); else if (type === "vec3") gl.uniform3fv(loc, v); else if (type === "vec4") gl.uniform4fv(loc, v);
  else if (type === "ivec2") gl.uniform2iv(loc, v);
};

export const glPresentation = (name) => {
  const t = glTransitions.find((x) => x.name === name);
  if (!t) throw new Error("unknown gl transition " + name);
  return makeHtmlInCanvasPresentation((canvas) => {
    const gl = canvas.getContext("webgl2", { premultipliedAlpha: true });
    const sh = (src, type) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(name + ": " + gl.getShaderInfoLog(s)); return s; };
    const prog = gl.createProgram(); gl.attachShader(prog, sh(VERT, gl.VERTEX_SHADER)); gl.attachShader(prog, sh(frag(t), gl.FRAGMENT_SHADER)); gl.linkProgram(prog);
    const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const tex = [gl.createTexture(), gl.createTexture()];
    const upload = (i, img) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, tex[i]);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      if (img) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img); };
    return {
      clear: () => { gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); },
      cleanup: () => { gl.deleteProgram(prog); tex.forEach((x) => gl.deleteTexture(x)); gl.deleteBuffer(buf); },
      // Remotion binds prevImage = the entering scene and nextImage = the exiting scene (see crosswarp source).
      draw: ({ prevImage, nextImage, width, height, time, passedProps }) => {
        gl.viewport(0, 0, canvas.width, canvas.height); gl.useProgram(prog);
        upload(0, nextImage); upload(1, prevImage);
        gl.uniform1i(gl.getUniformLocation(prog, "u_from"), 0); gl.uniform1i(gl.getUniformLocation(prog, "u_to"), 1);
        gl.uniform1f(gl.getUniformLocation(prog, "progress"), time); gl.uniform1f(gl.getUniformLocation(prog, "ratio"), width / height);
        for (const [k, ty] of Object.entries(t.paramsTypes || {})) setUniform(gl, prog, k, ty, (passedProps && passedProps[k]) ?? t.defaultParams[k]);
        const loc = gl.getAttribLocation(prog, "a_pos"); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      },
    };
  });
};

export const GlLab = ({ name }) => (
  <TransitionSeries>
    <TransitionSeries.Sequence durationInFrames={30}><Scene src="lab/a.jpg" /></TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={glPresentation(name)({})} timing={linearTiming({ durationInFrames: 20 })} />
    <TransitionSeries.Sequence durationInFrames={30}><Scene src="lab/b.jpg" /></TransitionSeries.Sequence>
  </TransitionSeries>
);
