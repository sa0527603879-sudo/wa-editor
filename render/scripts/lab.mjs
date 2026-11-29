// usage: node scripts/lab.mjs <compositionId> <propsJson> <frame> <out.png> [gl]
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";
import path from "path"; import { browserExecutable } from "./chrome.mjs";
import { slimPublic, cleanup } from "./public.mjs";
const [, , id, props, frame, out, gl] = process.argv;
import fs from "fs";
const inputProps = props.endsWith(".json") ? { timeline: JSON.parse(fs.readFileSync(props, "utf8")) } : JSON.parse(props);
const chromiumOptions = { gl: gl || "angle-egl" };
const slim = process.env.PUBLIC_DIR && inputProps.timeline ? slimPublic(path.resolve(process.env.PUBLIC_DIR), inputProps.timeline) : null;
const serveUrl = await bundle({ entryPoint: path.resolve("src/Root.jsx"), ...(slim ? { publicDir: slim } : process.env.PUBLIC_DIR ? { publicDir: path.resolve(process.env.PUBLIC_DIR) } : {}) });
const composition = await selectComposition({ serveUrl, id, inputProps, browserExecutable, chromiumOptions });
try { await renderStill({ composition, serveUrl, output: out, inputProps, frame: Number(frame), scale: Number(process.env.SCALE || 1), browserExecutable, chromiumOptions }); console.log("OK", out); }
catch (e) { console.log("FAIL", String(e.message || e).split("\n")[0].slice(0, 300)); }
cleanup(serveUrl, slim);
