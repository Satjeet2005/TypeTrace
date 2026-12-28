// Screenshots of the real app against the real engine: node e2e/shoot.mjs  (typetrace serve + vite on 5174)
import { chromium } from "@playwright/test";
import { fileURLToPath } from "node:url";
const fx = fileURLToPath(new URL("../fixtures", import.meta.url));
const OUT = process.env.OUT ?? "/tmp/gf/shots";
const BASE = "http://localhost:5174";
const b = await chromium.launch();
const cases = [
  ["hero", `${fx}/hero/screenshot.png`],
  ["fresh-roboto", `${fx}/fresh-roboto/screenshot.png`],
  ["mobile-nav", `${fx}/mobile-nav/screenshot.png`],
  ["state-equivalent", `${fx}/state-equivalent/screenshot.png`],
  ["state-unknown", `${fx}/state-unknown/screenshot.png`],
  ["state-short-jpeg", `${fx}/state-short-jpeg/screenshot.jpg`],
  ["fresh-new", process.env.FRESH ?? "/tmp/gf/fresh3.png"],
];
for (const [n, f] of cases) {
  const pg = await b.newPage({ viewport: { width: 1440, height: 900 } });
  await pg.goto(`${BASE}/upload`);
  if (n === "hero") await pg.screenshot({ path: `${OUT}/upload-empty.png` });
  await pg.setInputFiles("[data-testid=file-input]", f);
  await pg.waitForSelector("[data-testid=detect-notes]", { timeout: 120000 });
  if (n === "fresh-roboto") await pg.screenshot({ path: `${OUT}/upload-detected-dpr-guess.png` });
  await pg.click("[data-testid=analyse]");
  await pg.waitForSelector("[data-testid=regions]");
  if (n === "mobile-nav") await pg.screenshot({ path: `${OUT}/regions-mobile-nav.png` });
  await pg.click("[data-testid=analyse-regions]");
  await pg.waitForSelector("[data-testid=analyse]");
  if (n === "mobile-nav") { await pg.waitForTimeout(1500); await pg.screenshot({ path: `${OUT}/analyse-progress.png` }); }
  await pg.waitForSelector("[data-testid=result]", { timeout: 600000 });
  await pg.waitForTimeout(1500);
  await pg.screenshot({ path: `${OUT}/result-${n}.png` });
  console.log(n, await pg.getAttribute("[data-testid=result]", "data-verdict"));
  await pg.close();
}
await b.close();
