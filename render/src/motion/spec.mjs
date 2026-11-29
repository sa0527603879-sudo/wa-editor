// Bounded declarative motion format. No evaluation of user code, arbitrary styles or external assets.
export function validateMotion(timeline) {
  const fail = (path, message) => { throw new Error(`motion ${path}: ${message}`); };
  const obj = (v, keys, p) => {
    if (!v || typeof v !== "object" || Array.isArray(v) || Object.getPrototypeOf(v) !== Object.prototype) fail(p, "expected plain object");
    for (const k of Object.keys(v)) if (!keys.includes(k)) fail(p, `unknown field ${k}`);
  };
  const EPS = 1e-6; // tolerate float rounding (e.g. 6.34 - 2.74 = 3.5999...)
  const number = (v, min, max, p) => { if (typeof v !== "number" || !Number.isFinite(v) || v < min - EPS || v > max + EPS) fail(p, `expected number in [${min}, ${max}]`); };
  const choice = (v, values, p) => { if (!values.includes(v)) fail(p, "invalid choice"); };
  const string = (v, max, p) => { if (typeof v !== "string" || !v.trim() || v.length > max || /[\u0000-\u001f\u007f\u202a-\u202e]/u.test(v)) fail(p, "invalid text"); };
  if (!Object.hasOwn(timeline, "motion")) return;
  const scenes = timeline.motion;
  if (!Array.isArray(scenes) || scenes.length > 8) fail("scenes", "expected at most 8 scenes");
  number(timeline.duration, 0.1, 86400, "timeline.duration");
  number(timeline.fps, 1, 120, "timeline.fps");
  let priorEnd = 0;
  const ids = new Set();
  for (let i = 0; i < scenes.length; i++) {
    const s = scenes[i], p = `scenes[${i}]`;
    obj(s, ["id","s","e","purpose","evidence","background","layers"], p);
    string(s.id, 64, `${p}.id`);
    if (!/^[a-zA-Z0-9_-]+$/.test(s.id) || ids.has(s.id)) fail(p, "invalid or duplicate id");
    ids.add(s.id);
    number(s.s, 0, timeline.duration, `${p}.s`);
    number(s.e, s.s, Math.min(timeline.duration, s.s + 12), `${p}.e`);
    if (s.e - s.s < 1 || s.s < priorEnd || Math.round(s.e * timeline.fps) <= Math.round(s.s * timeline.fps)) fail(p, "scenes must be ordered, nonoverlapping and at least 1 second");
    priorEnd = s.e;
    for (const title of timeline.titles || []) if (Math.round(title.s * timeline.fps) < Math.round(s.e * timeline.fps) && Math.round(title.e * timeline.fps) > Math.round(s.s * timeline.fps)) fail(p, "overlaps a title");
    string(s.purpose, 240, `${p}.purpose`);
    string(s.evidence, 500, `${p}.evidence`);
    choice(s.background, ["ground","dark"], `${p}.background`);
    if (!Array.isArray(s.layers) || s.layers.length < 1 || s.layers.length > 32) fail(p, "expected 1–32 layers");
    const d = s.e - s.s;
    for (let j = 0; j < s.layers.length; j++) {
      const l = s.layers[j], q = `${p}.layers[${j}]`;
      obj(l, ["kind","x","y","w","h","start","end","enter","color","opacity","text","size","role","align","outline"], q);
      choice(l.kind, ["text","rect","circle","line"], `${q}.kind`);
      number(l.x, 0, 1, `${q}.x`); number(l.y, 0, 1, `${q}.y`);
      number(l.w, 0.005, 1, `${q}.w`); number(l.h, 0.005, 1, `${q}.h`);
      if (l.x + l.w > 1.000001 || l.y + l.h > 1.000001) fail(q, "box exceeds safe canvas");
      number(l.start, 0, d, `${q}.start`); number(l.end, l.start, d, `${q}.end`);
      if (l.end - l.start < Math.max(0.12, 1 / timeline.fps)) fail(q, "layer too short");
      choice(l.enter, ["none","fade","rise","pop"], `${q}.enter`);
      choice(l.color, ["text","accent","muted","ink"], `${q}.color`);
      if (l.opacity !== undefined) number(l.opacity, 0, 1, `${q}.opacity`);
      if (l.outline !== undefined && typeof l.outline !== "boolean") fail(q, "outline must be boolean");
      if (l.kind === "text") {
        string(l.text, 90, `${q}.text`);
        number(l.size, 0.025, l.role === "title" ? 0.22 : 0.10, `${q}.size`); // display numerals need big titles
        choice(l.role, ["caption","title","label"], `${q}.role`);
        choice(l.align, ["start","center","end"], `${q}.align`);
        if (l.outline !== undefined) fail(q, "outline is for shapes only");
      } else if (["text","size","role","align"].some(k => Object.hasOwn(l, k))) fail(q, "text fields require text layer");
    }
  }
}

export function motionPose(layer, t) {
  if (t < layer.start || t >= layer.end) return { visible:false, opacity:0, y:0, scale:1 };
  const d = layer.end - layer.start;
  const p = layer.enter === "none" ? 1 : Math.min(1, Math.max(0, (t-layer.start)/Math.min(0.35,d/2)));
  const eased = 1 - (1-p)**3;
  return {visible:true,opacity:(layer.opacity ?? 1)*eased,y:layer.enter==="rise"?(1-eased)*24:0,scale:layer.enter==="pop"?0.85+0.15*eased:1};
}
