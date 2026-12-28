// Real N-way equivalence-set view (real engine) at 1440x900 and 390x844 -> docs/ui/screenshots/candidates-parity/set-*.png
import { chromium } from "@playwright/test";
import { resolve } from "node:path";
const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/candidates-parity");
const browser = await chromium.launch();
for (const [vn, w, h] of [["1440x900", 1440, 900], ["390x844", 390, 844]]) {
  const page = await (await browser.newContext({ viewport: { width: w, height: h } })).newPage();
  await page.goto(base + "/upload");
  await page.setInputFiles("[data-testid=file-input]", resolve(root, "ui/fixtures/state-equivalent/screenshot.png"));
  await page.waitForSelector("[data-testid=analyse]:not([disabled])", { timeout: 60000 });
  await page.click("#optionsToggle");
  await page.fill("[data-testid=known-text]", "Quarterly report");
  await page.click("[data-testid=analyse]");
  await page.waitForSelector("[data-testid=result]", { timeout: 120000 });
  const url = page.url().replace("/result/", "/compare-candidates/");
  await page.goto(url);
  await page.waitForSelector("[data-testid=set-compare]");
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${out}/${vn}-set-stacked.png` });
  await page.click("[data-testid=set-tab-overlay]");
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${out}/${vn}-set-overlay.png` });
}
await browser.close();
