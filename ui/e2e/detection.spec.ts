import { expect, test } from "@playwright/test";

import { fileURLToPath } from "node:url";
const asset = (p: string) => fileURLToPath(new URL(`./assets/${p}`, import.meta.url));
test.setTimeout(120_000);

test("small text: Continue anyway goes to region select with the line included", async ({ page }) => {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(asset("tiny-text.png"));
  await page.getByTestId("continue-anyway").click({ timeout: 60_000 });
  await expect(page).toHaveURL(/\/regions$/);
  await expect(page.getByTestId("region-row").first()).toBeVisible();
});

test("blank image: empty prompt with a Draw box action", async ({ page }) => {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(asset("blank.png"));
  await expect(page.getByTestId("analyse")).toBeEnabled({ timeout: 60_000 });
  await page.getByTestId("analyse").click();
  await expect(page.getByTestId("empty-prompt")).toBeVisible();
  await expect(page.getByTestId("empty-draw")).toBeVisible();
});

test("many lines: warning notice and filter", async ({ page }) => {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(asset("many-lines.png"));
  await expect(page.getByTestId("analyse")).toBeEnabled({ timeout: 60_000 });
  await page.getByTestId("analyse").click();
  await expect(page.getByTestId("detect-notices")).toBeVisible();
  await expect(page.getByTestId("line-filter")).toBeVisible();
});

test("non-Latin (synthetic relabel): lines are disabled as unsupported", async ({ page }) => {
  await page.goto("/fixture-regions/saas-hero?nonlatin=1");
  await expect(page.getByTestId("detect-notices")).toContainText(/script|Latin/i);
  await expect(page.getByTestId("region-row").first()).toContainText(/unsupported/i);
});

// Real Chromium renders in Noto fonts, classified by the engine's Tesseract OSD pass (no relabelling).
for (const [file, script] of [["cyrillic", "Cyrillic"], ["greek", "Greek"], ["arabic", "Arabic"], ["japanese", "Japanese"]] as const) {
  test(`non-Latin (real engine): ${script} text is detected and refused as unsupported`, async ({ page }) => {
    await page.goto("/upload");
    await page.getByTestId("file-input").setInputFiles(asset(`nonlatin-${file}.png`));
    await expect(page.getByTestId("analyse")).toBeEnabled({ timeout: 60_000 });
    await page.getByTestId("analyse").click();
    await expect(page.getByTestId("detect-notices")).toContainText(/Latin/i, { timeout: 60_000 });
    await expect(page.getByTestId("region-row").filter({ hasText: script }).first()).toContainText(/unsupported/i);
  });
}
