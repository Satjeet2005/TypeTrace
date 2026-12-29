// Prototype vs React upload screen at the same states -> docs/ui/screenshots/upload-parity/
// usage: node e2e/upload-parity.mjs [baseUrl]   (needs `typetrace serve` for the React detect calls)
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const base = process.argv[2] ?? "http://localhost:5174";
const root = resolve(import.meta.dirname, "../..");
const out = resolve(root, "docs/ui/screenshots/upload-parity");
const proto = pathToFileURL(resolve(root, "docs/ui/typetrace-prototype.html")).href + "#upload";
const fx = (p) => resolve(root, "ui/fixtures", p);
const PRICING = fx("pricing-table/screenshot.png");
const ROBOTO = fx("fresh-roboto/screenshot.png");
const TINY = resolve(root, "ui/e2e/assets/tiny-text.png");
mkdirSync(out, { recursive: true });

const dragenter = (page) => page.evaluate(() => {
  const z = document.getElementById("dropZone");
  z.dispatchEvent(new DragEvent("dragenter", { bubbles: true, cancelable: true, dataTransfer: new DataTransfer() }));
});
const settle = (page, ms = 700) => page.waitForTimeout(ms);

// each state: [name, proto steps, react steps]; the right-hand side may have no prototype equivalent
const STATES = [
  ["empty", async () => {}, async () => {}],
  ["dragover", dragenter, dragenter],
  ["loaded", async (p) => { await p.setInputFiles("#fileInput", PRICING); await p.waitForSelector("#previewState:not(.hidden)"); },
             async (p) => { await p.setInputFiles("[data-testid=file-input]", PRICING); await p.waitForSelector("[data-testid=analyse]:not([disabled])", { timeout: 60000 }); }],
  ["options", async (p) => { await p.setInputFiles("#fileInput", PRICING); await p.waitForSelector("#previewState:not(.hidden)"); await p.click("#optionsToggle"); await p.click('[data-dpr="2×"]'); },
              async (p) => { await p.setInputFiles("[data-testid=file-input]", PRICING); await p.waitForSelector("[data-testid=analyse]:not([disabled])", { timeout: 60000 }); await p.click("#optionsToggle"); await p.click("[data-testid='dpr-2×']"); }],
  // no prototype equivalent below: the prototype has no detection, so its loaded state stands in
  ["dpr-guessed", async (p) => { await p.setInputFiles("#fileInput", ROBOTO); await p.waitForSelector("#previewState:not(.hidden)"); },
                  async (p) => { await p.setInputFiles("[data-testid=file-input]", ROBOTO); await p.waitForSelector("[data-testid=dpr-guess]", { timeout: 60000 }); }],
  ["text-too-small", async (p) => { await p.setInputFiles("#fileInput", TINY); await p.waitForSelector("#previewState:not(.hidden)"); },
                     async (p) => { await p.setInputFiles("[data-testid=file-input]", TINY); await p.waitForSelector("[data-testid=detect-notes]", { timeout: 60000 }); }],
  ["analysing", async (p) => { await p.setInputFiles("#fileInput", PRICING); await p.waitForSelector("#previewState:not(.hidden)"); await p.click("#analyseBtn"); await p.waitForTimeout(550); },
                async (p) => { // real upload progress, observed by throttling the upload to ~25 KB/s
                  const cdp = await p.context().newCDPSession(p);
                  await cdp.send("Network.enable");
                  await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: 25000 });
                  await p.setInputFiles("[data-testid=file-input]", PRICING); await p.waitForSelector("[data-testid=detecting]"); await p.waitForTimeout(500); }],
];
const VIEWS = [["1440x900", 1440, 900], ["390x844", 390, 844]];
const browser = await chromium.launch();
for (const [vn, w, h] of VIEWS) {
  for (const [name, protoStep, reactStep] of STATES) {
    for (const [kind, url, step] of [["proto", proto, protoStep], ["react", base + "/upload", reactStep]]) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
      const page = await ctx.newPage();
      page.on("pageerror", (e) => console.log(kind, vn, name, "PAGEERROR", e.message));
      await page.goto(url, { waitUntil: "networkidle" });
      await page.evaluate(() => document.fonts.ready);
      await page.addStyleTag({ content: "html{scroll-behavior:auto !important} .cloud-bank-left,.cloud-bank-right{animation:none !important}" });
      await step(page);
      await settle(page);
      await page.screenshot({ path: `${out}/${vn}-${name}-${kind}.png`, fullPage: false });
      await ctx.close();
    }
  }
}
await browser.close();
console.log("done");
