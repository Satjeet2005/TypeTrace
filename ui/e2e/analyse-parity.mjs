// Prototype tpl-analyse vs React Analysis progress -> docs/ui/screenshots/analyse-parity/
// React runs against the real engine (a 3-line fixture for running; a 38-line image for the slow state;
// a 502 on the start request for the error state; the real Cancel button for cancelled).
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/analyse-parity");
const proto = pathToFileURL(resolve(root, "docs/ui/typetrace-prototype.html")).href + "#analyse";
const fx = (n) => resolve(root, "ui/fixtures", n, "screenshot.png");
const asset = (n) => resolve(root, "ui/e2e/assets", n);
mkdirSync(out, { recursive: true });
const STATES = ["cancelled", "slow", "running", "error"]; // cancelled first: a cancelled job restarts fresh for slow; finished jobs are reused by the API
const browser = await chromium.launch();
for (const [vn, w, h] of [["1440x900", 1440, 900], ["390x844", 390, 844]]) {
  for (const name of STATES) {
    for (const kind of ["proto", "react"]) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
      const page = await ctx.newPage();
      page.on("pageerror", (e) => console.log(kind, vn, name, "PAGEERROR", e.message));
      if (kind === "proto") {
        await page.goto(proto, { waitUntil: "networkidle" });
        await page.evaluate(() => document.fonts.ready);
        if (name === "slow") await page.click('[data-demo="slow"]').catch(() => {});
        if (name === "error") await page.click('[data-demo="error"]').catch(() => {});
        if (name === "cancelled") { await page.waitForTimeout(1500); await page.click("#cancelBtn").catch(() => {}); }
        await page.waitForTimeout(name === "slow" ? 9500 : 2500);
      } else {
        if (name === "error") await page.route("**/v1/analyze?wait=false", (r) => r.fulfill({ status: 502, contentType: "application/json", body: JSON.stringify({ code: "bad_gateway", message: "The optimiser stream closed unexpectedly.", error_id: "err_fit_94a2c8" }) }));
        await page.goto(base + "/upload", { waitUntil: "networkidle" });
        await page.setInputFiles("[data-testid=file-input]", name === "slow" || name === "cancelled" || name === "running" ? asset("many-lines.png") : fx("saas-hero"));
        await page.waitForSelector("[data-testid=analyse]:not([disabled])", { timeout: 60000 });
        await page.click("[data-testid=analyse]");
        await page.waitForSelector("[data-testid=analyse-all]");
        await page.click("[data-testid=analyse-all]");
        await page.waitForSelector("[data-testid=stages]");
        if (name === "cancelled") { await page.waitForTimeout(1200); await page.click("[data-testid=cancel]"); await page.waitForSelector("[data-testid=analyse-error]", { timeout: 60000 }); }
        else if (name === "slow") await page.waitForSelector("[data-testid=slow]", { timeout: 60000 });
        else if (name === "error") await page.waitForSelector("[data-testid=analyse-error]");
        else await page.waitForTimeout(1800);
        await page.waitForTimeout(500);
      }
      await page.screenshot({ path: `${out}/${vn}-${name}-${kind}.png` });
      if (kind === "react" && (name === "slow" || name === "running")) { await page.click("[data-testid=cancel]").catch(() => {}); await page.waitForTimeout(800); }
      await ctx.close();
    }
  }
}
await browser.close();
console.log("done");
