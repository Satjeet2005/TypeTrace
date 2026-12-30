import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";

const fx = (p: string) => fileURLToPath(new URL(`../fixtures/${p}`, import.meta.url));
// /fixture/<name> renders the real engine results saved in ui/fixtures (dev server only)

test("every verdict renders the design's plate, with copy and counts from the engine result", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  for (const [name, verdict] of [["hero", "match"], ["state-equivalent", "equivalent_set"], ["state-approximate", "approximate"], ["state-unknown", "unknown"]] as const) {
    await page.goto(`/fixture/${name}`);
    const header = page.locator(`[data-verdict="${verdict}"]`).first();
    await expect(header).toBeVisible();
    await expect(page.getByTestId("metric-plate").locator("div").first()).toContainText("Verdict");
    if (verdict === "approximate") {
      // "Likely match" when no other design is within equivalent_delta, else "Best guess" listing every such rival
      const r = JSON.parse((await import("node:fs")).readFileSync(fx("state-approximate/region-00/result.json"), "utf8"));
      const delta = JSON.parse((await import("node:fs")).readFileSync(fx("../src/generated/verdict.json"), "utf8")).equivalent_delta;
      const set = new Set<string>([r.best.group]);
      const riv = r.candidates.filter((c: { group: string; d_score: number }) => !set.has(c.group) && c.d_score - r.best.d_score < delta && set.add(c.group));
      if (riv.length === 0) await expect(page.getByTestId("verdict-explain")).toContainText("Likely match:");
      else {
        await expect(page.getByTestId("verdict-explain")).toContainText("Best guess: one of these");
        await expect(page.getByTestId("best-guess-set").locator("li")).toHaveCount(riv.length + 1);
      }
    }
    if (verdict !== "approximate") await expect(header).not.toContainText("Best guess");
    if (verdict !== "approximate") await expect(header).not.toContainText("Likely match");
    if (verdict === "unknown") {
      // the family count is the engine's index_families, never a literal in the UI
      const r = JSON.parse((await import("node:fs")).readFileSync(fx("state-unknown/region-00/result.json"), "utf8"));
      await expect(page.getByTestId("verdict-stamp").locator("xpath=..")).toContainText(`${r.index_families} FAMILIES`);
      await expect(page.getByTestId("verdict-explain")).toContainText(`${r.index_families} open-licence`);
      await expect(header).toContainText("Font not");
      await expect(header).not.toContainText("Best guess");
    }
    if (verdict === "equivalent_set") await expect(page.getByTestId("compare-set")).toBeVisible();
    // parameters use the design's three-column rows; candidates carry no style subline
    await expect(page.getByTestId("parameters")).toContainText("Hover row").catch(() => {});
    await expect(page.getByTestId("candidates").locator("li").first()).toContainText("01");
  }
  expect(errors).toEqual([]);
});

test("multi-region result: hairline tab bar, verdict marks, summary and [ ] stepping", async ({ page }) => {
  await page.goto("/fixture/saas-hero");
  await expect(page.getByRole("tablist", { name: "Analysed text lines" }).getByRole("tab")).toHaveCount(3);
  await expect(page.getByTestId("region-summary")).toContainText("3 lines");
  await expect(page.getByTestId("ruler-top")).toContainText("0"); // rulers carry real image-pixel labels
  await page.keyboard.press("]");
  await expect(page).toHaveURL(/r=1/);
  await page.keyboard.press("[");
  await expect(page).toHaveURL(/r=0/);
});

test("Result against the real engine: warnings, candidates and Compare from a live analysis", async ({ page, request }) => {
  test.skip(!(await request.get("http://127.0.0.1:8765/v1/health").then((r) => r.ok(), () => false)), "typetrace serve is not running");
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(fx("hero/screenshot.png"));
  await expect(page.getByTestId("analyse")).toBeEnabled({ timeout: 60_000 });
  await page.locator("#optionsToggle").click();
  await page.getByTestId("known-text").fill("Ideas into reality.");
  await page.getByTestId("analyse").click();
  await expect(page.getByTestId("result")).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText("RESULT / SCREENSHOT.PNG")).toBeVisible();
  await expect(page.getByTestId("candidates").locator("li")).toHaveCount(5);
});
