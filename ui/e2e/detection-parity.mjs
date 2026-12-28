// Design (docs/ui/detection-states.html) vs React, the four detection edge states -> docs/ui/screenshots/detection-parity/
// React side runs against the real engine, except the non-Latin state: it is a dev fixture route that relabels a real
// detection as non-Latin (the engine's OCR is English-only, so real non-Latin text is read as Latin).
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/detection-parity");
const design = pathToFileURL(resolve(root, "docs/ui/detection-states.html")).href;
const asset = (n) => resolve(root, "ui/e2e/assets", n);
mkdirSync(out, { recursive: true });

const STATES = [
  ["small", "tiny-text.png", "upload"],
  ["empty", "blank.png", "regions"],
  ["many", "many-lines.png", "regions"],
  ["nonlatin", "nonlatin.png", "regions"],
];
const VIEWS = [["1440x900", 1440, 900], ["390x844", 390, 844]];
const browser = await chromium.launch();
for (const [vn, w, h] of VIEWS) {
  for (const [name, file, where] of STATES) {
    for (const kind of ["proto", "react"]) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
      const page = await ctx.newPage();
      page.on("pageerror", (e) => console.log(kind, vn, name, "PAGEERROR", e.message));
      if (kind === "proto") {
        await page.goto(design, { waitUntil: "networkidle" });
        await page.evaluate(() => document.fonts.ready);
        await page.addStyleTag({ content: ".cloud-bank-left,.cloud-bank-right{animation:none !important}" });
        await page.click(`[data-edge-state="${name}"]`);
      } else {
        if (name === "nonlatin") {
          await page.goto(base + "/fixture-regions/saas-hero?nonlatin=1", { waitUntil: "networkidle" });
          await page.waitForTimeout(1000);
          await page.screenshot({ path: `${out}/${vn}-${name}-${kind}.png`, fullPage: false });
          await ctx.close();
          continue;
        }
        await page.goto(base + "/upload", { waitUntil: "networkidle" });
        await page.addStyleTag({ content: ".cloud-bank-left,.cloud-bank-right{animation:none !important}" });
        await page.setInputFiles("[data-testid=file-input]", asset(file));
        if (where === "upload") await page.waitForSelector("[data-testid=small-notice]", { timeout: 60000 });
        else {
          await page.waitForSelector("[data-testid=analyse]:not([disabled])", { timeout: 60000 });
          await page.click("[data-testid=analyse]");
          await page.waitForSelector("[data-testid=regions]");
        }
      }
      await page.waitForTimeout(1000);
      await page.screenshot({ path: `${out}/${vn}-${name}-${kind}.png`, fullPage: false });
      await ctx.close();
    }
  }
}
await browser.close();
console.log("done");
