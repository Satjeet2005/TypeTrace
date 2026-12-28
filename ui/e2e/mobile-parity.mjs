// Design (docs/ui/mobile-result.html) vs React at 390x844, full page -> docs/ui/screenshots/mobile-parity/
// match / equivalent set: real engine fixtures via /fixture/<name>; compare gate: /compare at 390 px.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/mobile-parity");
const design = pathToFileURL(resolve(root, "docs/ui/mobile-result.html")).href;
mkdirSync(out, { recursive: true });
const STATES = [["match", "hero", "/fixture/hero"], ["set", "state-equivalent", "/fixture/state-equivalent"], ["compare", null, "/compare"]];
const browser = await chromium.launch();
for (const [name, , path] of STATES) {
  for (const kind of ["proto", "react"]) {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => console.log(kind, name, "PAGEERROR", e.message));
    await page.goto(kind === "proto" ? design : base + path, { waitUntil: "networkidle" });
    await page.evaluate(() => document.fonts.ready);
    if (kind === "proto") await page.evaluate((n) => document.querySelector(`[data-mobile-view="${n}"]`).click(), name);
    await page.waitForTimeout(900);
    await page.screenshot({ path: `${out}/390x844-${name}-${kind}.png`, fullPage: true });
    await ctx.close();
  }
}
await browser.close();
console.log("done");
