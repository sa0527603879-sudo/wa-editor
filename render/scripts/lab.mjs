// usage: node scripts/lab.mjs <compositionId> <propsJson> <frame> <out.png> [gl]
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";
import path from "path"; import { browserExecutable } from "./chrome.mjs";
const [, , id, props, frame, out, gl] = process.argv;
const inputProps = JSON.parse(props);
const chromiumOptions = gl ? { gl } : {};
const serveUrl = await bundle({ entryPoint: path.resolve("src/Root.jsx") });
const composition = await selectComposition({ serveUrl, id, inputProps, browserExecutable, chromiumOptions });
try { await renderStill({ composition, serveUrl, output: out, inputProps, frame: Number(frame), browserExecutable, chromiumOptions }); console.log("OK", out); }
catch (e) { console.log("FAIL", String(e.message || e).split("\n")[0].slice(0, 300)); }
