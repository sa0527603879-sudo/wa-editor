// usage: node scripts/render.mjs <timeline.json> <out.mp4> <publicDir> [scale]
// Renders a Reel timeline. Media paths in the timeline are relative to publicDir.
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";
import fs from "fs"; import path from "path"; import os from "os";
import { browserExecutable, chromiumOptions } from "./chrome.mjs";
const [, , tlPath, out, pub, scaleArg] = process.argv;
const timeline = JSON.parse(fs.readFileSync(tlPath, "utf8"));
const t0 = Date.now();
const serveUrl = await bundle({ entryPoint: path.resolve("src/Root.jsx"), publicDir: path.resolve(pub) });
const inputProps = { timeline };
const composition = await selectComposition({ serveUrl, id: "Reel", inputProps, browserExecutable, chromiumOptions });
const t1 = Date.now();
await renderMedia({ composition, serveUrl, codec: "h264", outputLocation: out, inputProps, browserExecutable, chromiumOptions, crf: 19,
  scale: Number(scaleArg || 1), ...(process.env.FRAMES ? { frameRange: process.env.FRAMES.split('-').map(Number) } : {}), concurrency: Math.max(1, os.cpus().length), audioCodec: "aac" });
console.log(JSON.stringify({ bundle_s: (t1 - t0) / 1000, render_s: (Date.now() - t1) / 1000, frames: composition.durationInFrames, out }));
