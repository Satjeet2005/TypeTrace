// Design (docs/ui/developers.html) vs React /developers -> docs/ui/screenshots/developers-parity/ (full page)
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/developers-parity");
const design = pathToFileURL(resolve(root, "docs/ui/developers.html")).href;
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
for (const [vn, w, h] of [["1440x900", 1440, 900], ["390x844", 390, 844]]) {
  for (const kind of ["proto", "react"]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => console.log(kind, vn, "PAGEERROR", e.message));
    await page.goto(kind === "proto" ? design : base + "/developers", { waitUntil: "networkidle" });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(900);
    await page.screenshot({ path: `${out}/${vn}-developers-${kind}.png`, fullPage: true });
    await ctx.close();
  }
}
await browser.close();
console.log("done");
