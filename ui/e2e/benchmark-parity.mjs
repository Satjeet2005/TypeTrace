// Benchmark empty state (React only: the design is the post-M5 report, which has no real data yet) -> docs/ui/screenshots/benchmark-parity/
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
const base = process.argv[2] ?? "http://localhost:5174";
const out = resolve(import.meta.dirname, "../../docs/ui/screenshots/benchmark-parity");
mkdirSync(out, { recursive: true });
const b = await chromium.launch();
for (const [vn, w, h] of [["1440x900", 1440, 900], ["390x844", 390, 844]]) {
  const p = await (await b.newContext({ viewport: { width: w, height: h } })).newPage();
  await p.goto(base + "/benchmark", { waitUntil: "networkidle" });
  await p.waitForTimeout(600);
  await p.screenshot({ path: `${out}/${vn}-empty-react.png` });
}
await b.close();
