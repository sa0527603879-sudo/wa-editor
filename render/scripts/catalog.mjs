// Renders the visual catalog with the real renderer: one specimen card per font.
// usage: node scripts/catalog.mjs [fontId ...]   -> ../catalog/fonts/<id>.jpg + ../catalog/index.html
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition, openBrowser } from "@remotion/renderer";
import { execFileSync } from "child_process";
import fs from "fs"; import path from "path"; import { cleanup } from "./public.mjs";
import { browserExecutable, chromiumOptions } from "./chrome.mjs";
const root = path.resolve(".."); const out = path.join(root, "catalog", "fonts"); fs.mkdirSync(out, { recursive: true });
const fonts = JSON.parse(fs.readFileSync(path.join(root, "design", "fonts.json"), "utf8")).fonts;
const only = process.argv.slice(2);
const serveUrl = await bundle({ entryPoint: path.resolve("src/Root.jsx") });
const browser = await openBrowser("chrome", { browserExecutable, chromiumOptions });
const t0 = Date.now();
for (const font of fonts.filter((f) => !only.length || only.includes(f.id))) {
  const partner = fonts.find((f) => f.id === font.pair_with[0]) || null;
  const inputProps = { font, partner };
  const comp = await selectComposition({ serveUrl, id: "FontCard", inputProps, puppeteerInstance: browser });
  const png = path.join(out, font.id + ".png");
  await renderStill({ composition: comp, serveUrl, output: png, inputProps, puppeteerInstance: browser });
  execFileSync("ffmpeg", ["-v", "error", "-y", "-i", png, "-vf", "scale=720:-2", "-q:v", "4", path.join(out, font.id + ".jpg")]);
  fs.rmSync(png); process.stdout.write(font.id + " ");
}
await browser.close({ silent: true }); cleanup(serveUrl);
console.log(`\n${fonts.length} cards in ${((Date.now() - t0) / 1000).toFixed(0)}s`);
