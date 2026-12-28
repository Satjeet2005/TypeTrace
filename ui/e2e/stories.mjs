// Screenshot every Storybook story: node e2e/stories.mjs <baseUrl> <outDir>  (against storybook-static or dev)
import { chromium } from "@playwright/test";
import fs from "node:fs";
const [base = "http://127.0.0.1:6107", out = "/tmp/gf/stories"] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const idx = await (await fetch(`${base}/index.json`)).json();
const b = await chromium.launch();
const bad = [];
for (const id of Object.keys(idx.entries)) {
  const pg = await b.newPage({ viewport: id.includes("mobile") ? { width: 390, height: 844 } : { width: 1440, height: 900 } });
  const errs = [];
  pg.on("pageerror", (e) => errs.push(e.message));
  await pg.goto(`${base}/iframe.html?id=${id}&viewMode=story`);
  await pg.waitForTimeout(1200);
  await pg.screenshot({ path: `${out}/${id}.png` });
  if (errs.length) bad.push([id, errs[0]]);
  await pg.close();
}
await b.close();
console.log(bad.length ? `page errors: ${JSON.stringify(bad)}` : "all stories rendered without page errors");
