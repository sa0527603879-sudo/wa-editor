// usage: node scripts/render.mjs <timeline.json> <out.mp4> <publicDir> [scale]
// Renders a Reel timeline. Media paths in the timeline are relative to publicDir.
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";
import fs from "fs"; import path from "path"; import os from "os";
import { browserExecutable, chromiumOptions } from "./chrome.mjs";
import { validateMotion } from "../src/motion/spec.mjs";
import { slimPublic, cleanup } from "./public.mjs";
const [, , tlPath, out, pub, scaleArg] = process.argv;
const timeline = JSON.parse(fs.readFileSync(tlPath, "utf8"));
validateMotion(timeline);
const available = os.availableParallelism?.() ?? os.cpus().length;
const concurrency = Number(process.env.RENDER_CONCURRENCY ?? Math.max(1, available));
if (!Number.isSafeInteger(concurrency) || concurrency < 1) throw new Error("RENDER_CONCURRENCY must be a positive integer");
const t0 = Date.now();
const slim = slimPublic(path.resolve(pub), timeline);
const serveUrl = await bundle({ entryPoint: path.resolve("src/Root.jsx"), publicDir: slim });
const inputProps = { timeline };
const composition = await selectComposition({ serveUrl, id: timeline.kind === "studio" ? "Studio" : "Reel", inputProps, browserExecutable, chromiumOptions });
const t1 = Date.now();
await renderMedia({ composition, serveUrl, codec: "h264", outputLocation: out, inputProps, browserExecutable, chromiumOptions, crf: 19,
  scale: Number(scaleArg || 1), ...(process.env.FRAMES ? { frameRange: process.env.FRAMES.split('-').map(Number) } : {}), concurrency, audioCodec: "aac" });
console.log(JSON.stringify({ bundle_s: (t1 - t0) / 1000, render_s: (Date.now() - t1) / 1000, frames: composition.durationInFrames, scale: Number(scaleArg || 1), concurrency, frame_range: process.env.FRAMES || null, out }));
cleanup(serveUrl, slim);
