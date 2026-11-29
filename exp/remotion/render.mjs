// usage: node render.mjs timeline.json out.mp4 [scale] [startSec endSec]
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";
import fs from "fs"; import path from "path";
const [,, tlPath, out, scaleArg, a, b] = process.argv;
const timeline = JSON.parse(fs.readFileSync(tlPath, "utf8"));
const t0 = Date.now();
const entry = path.resolve("src/Root.jsx");
const serveUrl = await bundle({ entryPoint: entry, publicDir: path.resolve(process.env.PUBLIC_DIR || "public") });
const tB = Date.now();
const browserExecutable = process.env.CHROME || undefined;
const comp = await selectComposition({ serveUrl, id: "Timeline", inputProps: { timeline }, browserExecutable });
const opts = { composition: comp, serveUrl, codec: "h264", outputLocation: out, inputProps: { timeline }, browserExecutable,
  scale: Number(scaleArg || 1), concurrency: Number(process.env.CONC || 2), crf: 18, onProgress: ({ progress }) => { if (Math.round(progress * 100) % 20 === 0) process.stderr.write(`p=${Math.round(progress * 100)}\n`); } };
if (a !== undefined) opts.frameRange = [Math.round(Number(a) * timeline.fps), Math.round(Number(b) * timeline.fps) - 1];
await renderMedia(opts);
console.log(JSON.stringify({ bundle_s: (tB - t0) / 1000, render_s: (Date.now() - tB) / 1000, frames: comp.durationInFrames, out }));
