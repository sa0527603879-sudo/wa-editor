// usage: node scripts/lab-batch.mjs <compositionId> <outDir> <frame> <jsonArrayOfProps>   -> one PNG per props + results.json
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition, openBrowser } from "@remotion/renderer";
import fs from "fs"; import path from "path"; import { cleanup } from "./public.mjs"; import { browserExecutable, chromiumOptions } from "./chrome.mjs";
const [, , id, outDir, frame, listPath] = process.argv;
const list = JSON.parse(fs.readFileSync(listPath, "utf8")); fs.mkdirSync(outDir, { recursive: true });
const serveUrl = await bundle({ entryPoint: path.resolve("src/Root.jsx") });
const browser = await openBrowser("chrome", { browserExecutable, chromiumOptions });
const results = [];
for (const item of list) {
  const out = path.join(outDir, item.key + ".png"); const logs = [];
  try {
    const composition = await selectComposition({ serveUrl, id, inputProps: item.props, puppeteerInstance: browser });
    await renderStill({ composition, serveUrl, output: out, inputProps: item.props, frame: Number(frame), puppeteerInstance: browser, timeoutInMilliseconds: 20000,
      onBrowserLog: (l) => { if (l.type === "error") logs.push(l.text.slice(0, 200)); } });
    results.push({ key: item.key, ok: true, logs });
  } catch (e) { results.push({ key: item.key, ok: false, error: String(e.message || e).split("\n")[0].slice(0, 240), logs }); }
  process.stdout.write(results.at(-1).ok ? "." : "x");
}
await browser.close({ silent: true }); cleanup(serveUrl);
fs.writeFileSync(path.join(outDir, "results.json"), JSON.stringify(results, null, 1)); console.log("\n", results.filter((r) => r.ok).length, "/", results.length, "rendered");
