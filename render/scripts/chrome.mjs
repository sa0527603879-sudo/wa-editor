import fs from "fs";
// Cloud sessions ship a Playwright headless shell; elsewhere Remotion downloads its own browser.
export const browserExecutable = process.env.CHROME || (() => {
  const base = "/opt/pw-browsers";
  if (!fs.existsSync(base)) return undefined;
  for (const d of fs.readdirSync(base)) if (d.startsWith("chromium_headless_shell")) {
    const p = `${base}/${d}/chrome-headless-shell-linux64/chrome-headless-shell`;
    if (fs.existsSync(p)) return p;
  }
  return undefined;
})();

// GPU effects (@remotion/effects) need ANGLE on EGL in headless Chrome; plain "angle"/"swangle" render white (verified 2026-11-29).
export const chromiumOptions = { gl: process.env.REMOTION_GL || "angle-egl" };
