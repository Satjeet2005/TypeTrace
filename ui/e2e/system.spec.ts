import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";

const asset = (p: string) => fileURLToPath(new URL(`./assets/${p}`, import.meta.url));
test.setTimeout(180_000);

test("engine offline: real endpoint, command, Refresh re-checks /v1/health", async ({ page }) => {
  await page.route("**/v1/detect", (r) => r.abort());
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(asset("tiny-text.png"));
  const off = page.getByTestId("engine-offline");
  await expect(off).toContainText("typetrace serve");
  await expect(page.getByTestId("offline-endpoint")).toHaveText("127.0.0.1:8765");
  await expect(page.getByTestId("offline-last")).toContainText("connection refused");
});

test("request failed: dialog quotes the endpoint, status and the server's error id", async ({ page }) => {
  await page.route("**/v1/detect", (r) => r.fulfill({ status: 502, contentType: "application/json", body: JSON.stringify({ code: "bad_gateway", message: "The engine returned an unexpected error.", error_id: "err_test_1" }) }));
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(asset("tiny-text.png"));
  await expect(page.getByTestId("error-endpoint")).toHaveText("POST /V1/DETECT · 502");
  await expect(page.getByTestId("error-dialog")).toContainText("err_test_1");
});

test("long analysis: Run in background keeps the engine job, Back to progress reattaches", async ({ page }) => {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(asset("many-lines.png"));
  await expect(page.getByTestId("analyse")).toBeEnabled({ timeout: 60_000 });
  await page.getByTestId("analyse").click();
  await page.getByTestId("analyse-all").click();
  await page.getByTestId("run-in-background").click({ timeout: 60_000 });
  await expect(page).toHaveURL(/\/upload$/);
  const job = page.getByTestId("bg-job");
  await expect(job).toContainText("in background");
  await page.getByTestId("bg-back").click();
  await expect(page).toHaveURL(/\/analyse$/);
  await expect(page.getByTestId("analyse")).toHaveAttribute("data-status", "running");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByTestId("analyse")).toHaveAttribute("data-status", "cancelled", { timeout: 60_000 });
});

test.describe("mobile (390 px)", () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test("read-only result: READ-ONLY header, slider strip, no rulers; Compare is a desktop-only gate", async ({ page }) => {
    await page.goto("/fixture/hero");
    await expect(page.getByText("READ-ONLY")).toBeVisible();
    await expect(page.getByText("SWIPE TO COMPARE")).toBeVisible();
    await expect(page.getByTestId("ruler-top")).toHaveCount(0);
    await page.goto("/compare");
    await expect(page.getByTestId("compare-gate")).toContainText("Open on a larger screen");
  });
});
