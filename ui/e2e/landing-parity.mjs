// Captures the prototype landing and the React landing at the same scroll positions, side by side.
// usage: node e2e/landing-parity.mjs [baseUrl]   (writes docs/ui/screenshots/landing-parity/)
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5173";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/landing-parity");
const proto = pathToFileURL(resolve(root, "docs/ui/typetrace-prototype.html")).href + "#landing";
const PS = [0, 0.1, 0.18, 0.3, 0.34, 0.44, 0.56, 0.68, 0.73, 0.8, 0.84, 0.9, 0.96, 1.0];
const VIEWS = [
  { name: "1440x900", width: 1440, height: 900 },
  { name: "390x844", width: 390, height: 844 },
];
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
for (const v of VIEWS) {
  for (const [kind, url] of [["proto", proto], ["react", base + "/"]]) {
    const ctx = await browser.newContext({ viewport: { width: v.width, height: v.height }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => console.log(kind, v.name, "PAGEERROR", e.message));
    await page.goto(url, { waitUntil: "networkidle" });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForSelector("#scrollTrack");
    await page.addStyleTag({ content: "html{scroll-behavior:auto !important}" });
    for (const p of PS) {
      await page.evaluate((p) => {
        const t = document.getElementById("scrollTrack");
        window.scrollTo({ top: Math.round((t.offsetHeight - window.innerHeight) * p), behavior: "instant" });
      }, p);
      // wait until the lerp has settled (the scene's inline styles stop changing)
      let prev = "", still = 0;
      for (let i = 0; i < 80 && still < 4; i++) {
        await page.waitForTimeout(250);
        const cur = await page.evaluate(() => ["loupePortal", "heroCopy", "specimenStage", "finaleCallout", "labCobalt"].map((id) => document.getElementById(id).style.cssText).join("|"));
        still = cur === prev ? still + 1 : 0;
        prev = cur;
      }
      await page.screenshot({ path: `${out}/${v.name}-p${String(Math.round(p * 100)).padStart(3, "0")}-${kind}.png` });
    }
    await ctx.close();
  }
}
await browser.close();
console.log("done");
