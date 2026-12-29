// Prototype vs React candidate compare -> docs/ui/screenshots/candidates-parity/
// usage: node e2e/candidates-parity.mjs [baseUrl]   (React side shows the landing's real hero analysis: Inter vs the engine's runners)
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/candidates-parity");
const proto = pathToFileURL(resolve(root, "docs/ui/typetrace-prototype.html")).href + "#compare-candidates";
mkdirSync(out, { recursive: true });
const none = async () => {};
const STATES = [
  ["stacked", none, none],
  ["outline-off", (p) => p.click("#diffToggleBtn"), (p) => p.click("[data-testid=diff-toggle]")],
  ["superimpose", (p) => p.click("#phraseOverlayTab"), (p) => p.click("[data-testid=tab-superimpose]")],
  ["glyphs-overlay", (p) => p.click("#modeSuperBtn"), (p) => p.click("[data-testid=glyph-super]")],
  ["runner-3", (p) => p.click('#candidateSelectorList button:nth-child(2)'), (p) => p.click("[data-testid=runner-3]")],
];
const VIEWS = [["1440x900", 1440, 900], ["390x844", 390, 844]];
const browser = await chromium.launch();
for (const [vn, w, h] of VIEWS) {
  for (const [name, protoStep, reactStep] of STATES) {
    for (const [kind, url, step] of [["proto", proto, protoStep], ["react", base + "/compare-candidates", reactStep]]) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
      const page = await ctx.newPage();
      page.on("pageerror", (e) => console.log(kind, vn, name, "PAGEERROR", e.message));
      await page.goto(url, { waitUntil: "networkidle" });
      await page.evaluate(() => document.fonts.ready);
      await step(page);
      await page.waitForTimeout(900);
      await page.screenshot({ path: `${out}/${vn}-${name}-${kind}.png`, fullPage: true });
      await ctx.close();
    }
  }
}
await browser.close();
console.log("done");
