// Design (docs/ui/system-states.html) vs React, the five system states -> docs/ui/screenshots/system-parity/
// React side: real engine for the long run; offline / failed / loading are produced by intercepting the browser's requests
// (abort, 502 with a server-style error body, never-answering request), since the engine can't be made to fail on demand.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/system-parity");
const design = pathToFileURL(resolve(root, "docs/ui/system-states.html")).href;
const asset = (n) => resolve(root, "ui/e2e/assets", n);
mkdirSync(out, { recursive: true });
const STATES = ["offline", "failed", "loading-result", "loading-compare", "long-run"];
const VIEWS = [["1440x900", 1440, 900], ["390x844", 390, 844]];
const hold = () => new Promise(() => {});

const browser = await chromium.launch();
for (const [vn, w, h] of VIEWS) {
  for (const name of STATES) {
    for (const kind of ["proto", "react"]) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
      const page = await ctx.newPage();
      page.on("pageerror", (e) => console.log(kind, vn, name, "PAGEERROR", e.message));
      if (kind === "proto") {
        await page.goto(design, { waitUntil: "networkidle" });
        await page.evaluate(() => document.fonts.ready);
        await page.click(`[data-sys-state="${name}"]`);
      } else if (name === "offline") {
        await page.route("**/v1/detect", (r) => r.abort());
        await page.goto(base + "/upload", { waitUntil: "networkidle" });
        await page.setInputFiles("[data-testid=file-input]", asset("tiny-text.png"));
        await page.waitForSelector("[data-testid=engine-offline]");
      } else if (name === "failed") {
        await page.route("**/v1/analyze/*", (r) => r.fulfill({ status: 502, contentType: "application/json", body: JSON.stringify({ code: "bad_gateway", message: "The engine returned an unexpected error while fitting the selected region.", error_id: "err_req_7c41b9" }) }));
        await page.goto(base + "/result/demo", { waitUntil: "networkidle" });
        await page.waitForSelector("[data-testid=error-dialog]");
      } else if (name === "loading-result") {
        await page.route("**/v1/analyze/*", hold);
        await page.goto(base + "/result/demo");
        await page.waitForSelector("[data-testid=result-skeleton]");
      } else if (name === "loading-compare") {
        await page.route("**/v1/compare", hold);
        await page.goto(base + "/compare", { waitUntil: "networkidle" });
        await page.setInputFiles("[data-testid=design-input]", asset("tiny-text.png"));
        await page.setInputFiles("[data-testid=build-input]", asset("tiny-text.png"));
        await page.click("[data-testid=run-compare]");
        await page.waitForSelector("[data-testid=compare-skeleton]");
      } else {
        await page.goto(base + "/upload", { waitUntil: "networkidle" });
        await page.setInputFiles("[data-testid=file-input]", asset("many-lines.png"));
        await page.waitForSelector("[data-testid=analyse]:not([disabled])", { timeout: 60000 });
        await page.click("[data-testid=analyse]");
        await page.click("[data-testid=analyse-all]");
        await page.waitForSelector("[data-testid=slow]", { timeout: 60000 });
      }
      await page.waitForTimeout(800);
      await page.screenshot({ path: `${out}/${vn}-${name}-${kind}.png` });
      if (name === "long-run" && kind === "react") {
        await page.click("[data-testid=run-in-background]");
        await page.waitForSelector("[data-testid=bg-job]");
        await page.waitForTimeout(800);
        await page.screenshot({ path: `${out}/${vn}-long-run-background-react.png` });
        await page.click("[data-testid=bg-back]");
        await page.click("text=Cancel");
      }
      await ctx.close();
    }
  }
}
await browser.close();
console.log("done");
