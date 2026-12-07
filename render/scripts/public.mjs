// Remotion's bundler COPIES the whole publicDir into every bundle (1.9 GB per render with the corpus folder,
// which filled the disk on 2026-11-29). Give it a slim directory with hard links to only the files a timeline uses.
import fs from "fs"; import path from "path"; import os from "os";
export const timelineMedia = (tl) => [...new Set([...(tl.clips || []).map((c) => c.src), ...["audio", "music"].filter((k) => tl[k]).map((k) => tl[k].src),
  ...(tl.sfx || []).map((x) => x.src)])];
export function slimPublic(pub, tl) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-pub-"));
  for (const rel of timelineMedia(tl)) {
    const src = path.resolve(pub, rel), dst = path.join(dir, rel);
    if (!fs.existsSync(src)) throw new Error(`missing media ${src}`);
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    try { fs.linkSync(fs.realpathSync(src), dst); } catch { fs.copyFileSync(src, dst); }
  }
  return dir;
}
export const cleanup = (...dirs) => dirs.forEach((d) => { try { if (d && d.startsWith(os.tmpdir())) fs.rmSync(d.replace(/^file:\/\//, ""), { recursive: true, force: true }); } catch {} });
