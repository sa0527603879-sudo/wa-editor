// Remotion's bundler COPIES the whole publicDir into every bundle (1.9 GB per render with the corpus folder,
// which filled the disk on 2026-11-29). Give it a slim directory with hard links to only the files a timeline uses.
import fs from "fs"; import path from "path"; import os from "os";
const seqFrames = (c, fps) => { const a = Math.round(c.in * fps), b = Math.round(c.out * fps), out = [];
  for (let i = a; i <= b; i++) out.push(`${c.seq}/${String(i).padStart(6, "0")}.webp`); return out; };
export const timelineMedia = (tl) => [...new Set([...(tl.clips || []).flatMap((c) => c.seq ? seqFrames(c, tl.fps || 30) : [c.src]), ...["audio", "music"].filter((k) => tl[k]).map((k) => tl[k].src),
  ...(tl.sfx || []).map((x) => x.src), ...(tl.fonts || []).map((f) => f.src), ...(tl.plate ? [tl.plate.src] : []), ...(tl.overlays || []).map((o) => o.src)])];
export function slimPublic(pub, tl) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-pub-"));
  for (const rel of timelineMedia(tl)) {
    const src = path.resolve(pub, rel), dst = path.join(dir, rel);
    if (!fs.existsSync(src)) { if (/\/\d{6}\.webp$/.test(rel)) continue; throw new Error(`missing media ${src}`); }
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    try { fs.linkSync(fs.realpathSync(src), dst); } catch { fs.copyFileSync(src, dst); }
  }
  return dir;
}
export const cleanup = (...dirs) => dirs.forEach((d) => { try { if (d && d.startsWith(os.tmpdir())) fs.rmSync(d.replace(/^file:\/\//, ""), { recursive: true, force: true }); } catch {} });
