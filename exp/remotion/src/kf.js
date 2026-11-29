// Keyframes: [{t, v, ease}] in seconds relative to layer start; ease: linear|in|out|inout|spring-ish "back"
const E = {
  linear: (x) => x,
  in: (x) => x * x * x,
  out: (x) => 1 - Math.pow(1 - x, 3),
  inout: (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
  back: (x) => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); },
};
export function val(kfs, t, dflt) {
  if (kfs === undefined || kfs === null) return dflt;
  if (typeof kfs === "number") return kfs;
  if (!kfs.length) return dflt;
  if (t <= kfs[0].t) return kfs[0].v;
  for (let i = 1; i < kfs.length; i++) {
    if (t <= kfs[i].t) {
      const a = kfs[i - 1], b = kfs[i];
      const x = (t - a.t) / Math.max(1e-6, b.t - a.t);
      return a.v + (b.v - a.v) * (E[b.ease || "inout"] || E.inout)(x);
    }
  }
  return kfs[kfs.length - 1].v;
}
