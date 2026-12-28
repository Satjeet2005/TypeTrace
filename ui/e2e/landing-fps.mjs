// Records a 10 s scripted full scroll of the prototype and the React landing (video + frame stats).
// usage: node e2e/landing-fps.mjs [baseUrl]   -> docs/ui/screenshots/landing-parity/video/
import { chromium } from "@playwright/test";
import { mkdirSync, renameSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/landing-parity/video");
mkdirSync(out, { recursive: true });
const proto = pathToFileURL(resolve(root, "docs/ui/typetrace-prototype.html")).href + "#landing";
const NOVIDEO = process.env.NOVIDEO === "1";
const browser = await chromium.launch({ args: process.env.GPU === "1" ? ["--use-gl=egl", "--enable-gpu-rasterization", "--ignore-gpu-blocklist", "--enable-zero-copy"] : [] });
const report = {};
for (const [kind, url] of [["prototype", proto], ["react", base + "/"]]) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, ...(NOVIDEO ? {} : { recordVideo: { dir: out, size: { width: 960, height: 600 } } }) });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: "networkidle" });
  await page.evaluate(() => document.fonts.ready);
  await page.addStyleTag({ content: "html{scroll-behavior:auto !important}" + (process.env.DIAG === "noclouds" ? ".cloud-bank-left,.cloud-bank-right{animation:none !important}" : "") + (process.env.DIAG === "nofilters" ? "svg *{filter:none !important} *{backdrop-filter:none !important}" : "") });
  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Performance.enable");
  const metric = async (n) => (await cdp.send("Performance.getMetrics")).metrics.find((m) => m.name === n)?.value ?? 0;
  const l0 = await metric("LayoutCount");
  const s0 = await metric("RecalcStyleCount");
  const stats = await page.evaluate(
    () =>
      new Promise((done) => {
        const t = document.getElementById("scrollTrack");
        const max = t.offsetHeight - window.innerHeight;
        const dur = 10000;
        const deltas = [];
        let last = performance.now();
        const start = last;
        const step = (now) => {
          deltas.push(now - last);
          last = now;
          const k = Math.min(1, (now - start) / dur);
          window.scrollTo({ top: Math.round(max * k), behavior: "instant" });
          if (k < 1) requestAnimationFrame(step);
          else done(deltas);
        };
        requestAnimationFrame(step);
      }),
  );
  const layouts = (await metric("LayoutCount")) - l0;
  const styles = (await metric("RecalcStyleCount")) - s0;
  const sorted = [...stats].sort((a, b) => a - b);
  const q = (x) => +sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * x))].toFixed(1);
  report[kind] = {
    frames: stats.length,
    fps_mean: +((stats.length / stats.reduce((a, b) => a + b, 0)) * 1000).toFixed(1),
    frame_ms_p50: q(0.5),
    frame_ms_p95: q(0.95),
    frame_ms_max: +sorted.at(-1).toFixed(1),
    pct_frames_over_20ms: +((100 * stats.filter((d) => d > 20).length) / stats.length).toFixed(1),
    layouts_per_frame: +(layouts / stats.length).toFixed(2),
    style_recalcs_per_frame: +(styles / stats.length).toFixed(2),
  };
  const vid = page.video();
  await ctx.close();
  if (vid) renameSync(await vid.path(), `${out}/landing-${kind}.webm`);
}
await browser.close();
writeFileSync(`${out}/fps${NOVIDEO ? "-novideo" : ""}${process.env.GPU === "1" ? "-gpu" : ""}.json`, JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
