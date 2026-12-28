// Design (docs/ui/result-all-verdicts.html) vs React Result, same verdict states -> docs/ui/screenshots/result-parity/
// React side: dev route /fixture/<name> (real engine results from ui/fixtures).
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/result-parity");
const design = pathToFileURL(resolve(root, "docs/ui/result-all-verdicts.html")).href;
mkdirSync(out, { recursive: true });
const STATES = [["tabs-multi-region", 0, "saas-hero"], ["a1-match", 0, "hero"], ["a2-equivalent", 1, "state-equivalent"], ["a3-approximate", 2, "state-approximate"], ["a4-unknown", 3, "state-unknown"]];
const VIEWS = [["1440x900", 1440, 900], ["390x844", 390, 844]];
const browser = await chromium.launch();
for (const [vn, w, h] of VIEWS) {
  for (const [name, idx, fx] of STATES) {
    for (const kind of ["proto", "react"]) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
      const page = await ctx.newPage();
      page.on("pageerror", (e) => console.log(kind, vn, name, "PAGEERROR", e.message));
      await page.goto(kind === "proto" ? design : `${base}/fixture/${fx}`, { waitUntil: "networkidle" });
      await page.evaluate(() => document.fonts.ready);
      if (kind === "proto") await page.click(`[data-region-idx="${idx}"]`);
      await page.waitForTimeout(900);
      await page.screenshot({ path: `${out}/${vn}-${name}-${kind}.png`, fullPage: false });
      await ctx.close();
    }
  }
}
await browser.close();
console.log("done");
