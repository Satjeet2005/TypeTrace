import { expect, test, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

const fx = (p: string) => fileURLToPath(new URL(`../fixtures/${p}`, import.meta.url));

test.beforeAll(async ({ request }) => {
  const ok = await request.get("http://127.0.0.1:8765/v1/health").then((r) => r.ok(), () => false);
  test.skip(!ok, "typetrace serve is not running");
});

/** Upload the hero fixture with its known text and land on the real Result. */
async function toResult(page: Page) {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(fx("hero/screenshot.png"));
  await expect(page.getByTestId("analyse")).toBeEnabled({ timeout: 60_000 });
  await page.locator("#optionsToggle").click();
  await page.getByTestId("known-text").fill("Ideas into reality.");
  await page.getByTestId("analyse").click();
  await expect(page.getByTestId("result")).toBeVisible({ timeout: 120_000 });
}

test("Result Compare → opens the proof sheet for the real analysis; decisions come from candidates[]", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await toResult(page);
  const first = page.getByTestId("candidates").locator("li").nth(1);
  await first.hover();
  await first.getByRole("button", { name: "Compare →" }).click();
  await expect(page).toHaveURL(/\/compare-candidates\/[^/]+\?r=0&rank=1/);
  const sheet = page.getByTestId("candidate-compare");
  await expect(sheet).toBeVisible();
  await expect(page.getByTestId("matchup")).toContainText("Inter");
  await expect(page.getByTestId("matchup")).toContainText("vs.");
  // ledger: runner list and specs rows from the engine's candidates (hero: Inter vs DM Sans, residuals 0.102 / 0.670)
  await expect(page.getByTestId("runner-2")).toContainText("DM Sans");
  await expect(page.getByTestId("runner-2")).toContainText("+0.5");
  await expect(page.getByTestId("specs")).toContainText("0.102");
  await expect(page.getByTestId("specs")).toContainText("Residual");
  await expect(page.getByTestId("specs")).not.toContainText("Line height");
  // decisive characters are the engine's disambiguating_chars, no invented foundry cues
  await expect(page.getByTestId("glyph-grid").locator("button")).toHaveCount(5);
  for (const cue of ["tighter bowl", "no spur", "straight leg", "flat beak"]) await expect(sheet).not.toContainText(cue);
  await expect(page.getByTestId("glyph-K")).toContainText("U+004B");
  // modes and shortcuts
  await expect(page.getByTestId("diff-outline")).toBeVisible();
  await page.keyboard.press("d");
  await expect(page.getByTestId("diff-outline")).toHaveCount(0);
  await page.getByTestId("tab-superimpose").click();
  await expect(page.getByTestId("overlay-stage")).toBeVisible();
  await expect(page.getByTestId("diff-toggle")).toBeDisabled();
  await page.getByTestId("tab-stacked").click();
  await page.getByTestId("glyph-side").click();
  await expect(page.getByTestId("glyph-K")).toHaveAttribute("data-overlay", "false");
  await page.getByTestId("glyph-K").click();
  await expect(page.getByTestId("glyph-K")).toHaveAttribute("data-overlay", "true");
  await page.keyboard.press("s");
  await expect(page.getByTestId("glyph-K")).toHaveAttribute("data-overlay", "true"); // all overlaid in superimpose mode
  // live editing is synced to both lines
  await page.getByTestId("left-specimen").fill("Hamburg");
  await expect(page.getByTestId("right-specimen")).toHaveText("Hamburg");
  await expect(page.getByTestId("width-delta")).toHaveText(/same width|px (wider|tighter)/);
  // switching the runner updates the matchup
  await page.getByTestId("runner-3").click();
  await expect(page.getByTestId("matchup")).toContainText("Roboto");
  expect(errors).toEqual([]);
});

test("Switch stores a user-selected choice and the Result CSS follows it; Keep restores the engine best", async ({ page }) => {
  await toResult(page);
  const best = await page.getByTestId("code-output").innerText();
  const first = page.getByTestId("candidates").locator("li").nth(1);
  await first.hover();
  await first.getByRole("button", { name: "Compare →" }).click();
  await page.getByTestId("switch").click();
  await expect(page.getByTestId("result")).toBeVisible();
  await expect(page.getByTestId("user-selected")).toContainText("User-selected: DM Sans");
  const switched = await page.getByTestId("code-output").innerText();
  expect(switched).toContain("'DM Sans'");
  expect(switched).not.toBe(best);
  // and back
  const li = page.getByTestId("candidates").locator("li").nth(1);
  await li.hover();
  await li.getByRole("button", { name: "Compare →" }).click();
  await page.getByTestId("keep").click();
  await expect(page.getByTestId("user-selected")).toHaveCount(0);
  expect(await page.getByTestId("code-output").innerText()).toBe(best);
});

test("the landing's Proof sheet link opens the proof sheet on the real hero analysis", async ({ page }) => {
  await page.goto("/");
  await page.locator('footer [data-nav="compare-candidates"], [data-nav="compare-candidates"]').first().click({ force: true });
  await expect(page).toHaveURL(/\/compare-candidates$/);
  await expect(page.getByTestId("matchup")).toContainText("Inter");
  await page.getByRole("link", { name: "← Result" }).click();
  await expect(page).toHaveURL(/\/$/);
});

test("equivalent set: Compare the set opens the N-way view with every member's name and licence", async ({ page }) => {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(fx("state-equivalent/screenshot.png"));
  await expect(page.getByTestId("analyse")).toBeEnabled({ timeout: 60_000 });
  await page.locator("#optionsToggle").click();
  await page.getByTestId("known-text").fill("Quarterly report");
  await page.getByTestId("analyse").click();
  await expect(page.getByTestId("result")).toBeVisible({ timeout: 120_000 });
  await page.getByTestId("compare-set").click();
  await expect(page.getByTestId("set-compare")).toBeVisible();
  const rows = page.getByTestId("set-member");
  expect(await rows.count()).toBeGreaterThan(1);
  await expect(rows.first()).toContainText(/OFL-1\.1/);
  await expect(page.getByTestId("set-members")).toContainText("Anek Latin");
  await page.getByTestId("set-tab-overlay").click();
  await expect(page.getByTestId("set-overlay")).toBeVisible();
});
