// Prototype tpl-compare vs React Compare mode (real /v1/compare on fixtures/compare) -> docs/ui/screenshots/compare-parity/
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/compare-parity");
const proto = pathToFileURL(resolve(root, "docs/ui/typetrace-prototype.html")).href + "#compare";
const fx = (n) => resolve(root, "ui/fixtures/compare", n);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
for (const [vn, w, h] of [["1440x900", 1440, 900], ["390x844", 390, 844]]) {
  for (const kind of ["proto", "react"]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => console.log(kind, vn, "PAGEERROR", e.message));
    if (kind === "proto") {
      await page.goto(proto, { waitUntil: "networkidle" });
      await page.evaluate(() => document.fonts.ready);
    } else {
      await page.goto(base + "/compare", { waitUntil: "networkidle" });
      if (vn === "1440x900") {
        await page.screenshot({ path: `${out}/${vn}-pick-react.png` });
        await page.setInputFiles("[data-testid=design-input]", fx("design.png"));
        await page.setInputFiles("[data-testid=build-input]", fx("build.png"));
        await page.click("[data-testid=run-compare]");
        await page.waitForSelector("[data-testid=compare]", { timeout: 120000 });
      }
    }
    await page.waitForTimeout(1200);
    await page.screenshot({ path: `${out}/${vn}-result-${kind}.png`, fullPage: false });
    await ctx.close();
  }
}
await browser.close();
console.log("done");
