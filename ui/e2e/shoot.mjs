import { chromium } from "@playwright/test";
import fs from "fs";
const fx = "/home/satjeet/Desktop/font finder/ui/fixtures";
const fresh = "/tmp/gf/fresh.html";
fs.writeFileSync(fresh, `<body style="margin:0;background:#fff"><div style="padding:48px 56px;font:700 44px/1.1 'Roboto',sans-serif;letter-spacing:-0.5px">Ship faster with fewer surprises</div></body>`);
const b = await chromium.launch({ args: ["--font-render-hinting=none"] });
const pg0 = await b.newPage({ viewport: { width: 900, height: 200 }, deviceScaleFactor: 2 });
await pg0.goto("file://" + fresh); await pg0.screenshot({ path: "/tmp/gf/fresh.png" });
const cases = [["hero", fx + "/hero/screenshot.png"], ["mobile-nav", fx + "/mobile-nav/screenshot.png"], ["state-equivalent", fx + "/state-equivalent/screenshot.png"], ["state-approximate", fx + "/state-approximate/screenshot.jpg"], ["state-unknown", fx + "/state-unknown/screenshot.png"], ["fresh", "/tmp/gf/fresh.png"]];
for (const [n, f] of cases) {
  const pg = await b.newPage({ viewport: { width: 1440, height: 900 } });
  await pg.goto("http://localhost:5174/upload");
  if (n === "hero") await pg.screenshot({ path: `/tmp/gf/shots/upload-empty.png` });
  await pg.setInputFiles("[data-testid=file-input]", f);
  await pg.waitForSelector("[data-testid=detect-notes]", { timeout: 60000 });
  if (n === "hero") await pg.screenshot({ path: `/tmp/gf/shots/upload-detected.png` });
  await pg.click("[data-testid=analyse]");
  await pg.waitForSelector("[data-testid=result]", { timeout: 300000 });
  await pg.waitForTimeout(1500);
  await pg.screenshot({ path: `/tmp/gf/shots/result-${n}.png` });
  console.log(n, await pg.getAttribute("[data-testid=result]", "data-verdict"));
  await pg.close();
}
await b.close();
