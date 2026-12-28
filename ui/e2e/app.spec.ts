import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";

const fx = (p: string) => fileURLToPath(new URL(`../fixtures/${p}`, import.meta.url));

test.beforeAll(async ({ request }) => {
  const ok = await request.get("http://127.0.0.1:8765/v1/health").then((r) => r.ok(), () => false);
  test.skip(!ok, "typetrace serve is not running");
});

test("upload to result against the real engine (hero: match, DPR unknown)", async ({ page }) => {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(fx("hero/screenshot.png"));
  await expect(page.getByTestId("detect-notes")).toBeVisible({ timeout: 60_000 });
  await page.getByTestId("analyse").click();
  await page.getByTestId("analyse-regions").click();
  await expect(page.getByTestId("result")).toBeVisible({ timeout: 300_000 });
  await expect(page.getByTestId("result")).toHaveAttribute("data-verdict", /match|equivalent_set|approximate/);
});

test("a wide screenshot gets a DPR guess before analysis", async ({ page }) => {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(fx("fresh-roboto/screenshot.png"));
  await expect(page.getByTestId("dpr-guess")).toContainText("2×", { timeout: 60_000 });
});

test("unsupported files are rejected before any request", async ({ page }) => {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles({ name: "a.txt", mimeType: "text/plain", buffer: Buffer.from("hi") });
  await expect(page.getByRole("alert")).toContainText("PNG, JPEG or WebP");
});

test("cancel stops the analysis", async ({ page }) => {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(fx("saas-hero/screenshot.png"));
  await expect(page.getByTestId("detect-notes")).toBeVisible({ timeout: 60_000 });
  await page.getByTestId("analyse").click();
  await page.getByTestId("analyse-regions").click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByTestId("analyse")).toHaveAttribute("data-status", "cancelled", { timeout: 60_000 });
});
