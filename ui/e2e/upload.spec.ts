import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const fx = (p: string) => fileURLToPath(new URL(`../fixtures/${p}`, import.meta.url));
const asset = (p: string) => fileURLToPath(new URL(`./assets/${p}`, import.meta.url));

test.beforeAll(async ({ request }) => {
  const ok = await request.get("http://127.0.0.1:8765/v1/health").then((r) => r.ok(), () => false);
  test.skip(!ok, "typetrace serve is not running");
});

/** Dispatch a real drop / paste of `file` the way a browser does (DataTransfer carrying a File). */
async function transfer(page: Page, kind: "drop" | "paste", name: string, type: string, base64: string) {
  await page.evaluate(
    ([kind, name, type, b64]) => {
      const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
      const dt = new DataTransfer();
      dt.items.add(new File([bytes], name, { type }));
      if (kind === "drop") {
        const z = document.getElementById("dropZone")!;
        z.dispatchEvent(new DragEvent("dragenter", { bubbles: true, cancelable: true, dataTransfer: dt }));
        z.dispatchEvent(new DragEvent("drop", { bubbles: true, cancelable: true, dataTransfer: dt }));
      } else {
        const e = new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt });
        document.body.dispatchEvent(e);
      }
    },
    [kind, name, type, base64] as const,
  );
}
const b64 = (path: string) => readFileSync(path).toString("base64");
const ready = (page: Page) => expect(page.getByTestId("analyse")).toBeEnabled({ timeout: 60_000 });

test.beforeEach(async ({ page }) => {
  await page.goto("/upload");
});

test("dropping a screenshot loads Plate 01 and runs the real detection", async ({ page }) => {
  await expect(page.getByText("PLATE 01 / READY")).toBeVisible();
  await transfer(page, "drop", "pricing.png", "image/png", b64(fx("pricing-table/screenshot.png")));
  await expect(page.getByText("PLATE 01 / LOADED")).toBeVisible();
  await expect(page.getByText("pricing.png")).toBeVisible();
  await expect(page.getByText("1960 × 920 px")).toBeVisible();
  await ready(page);
});

test("a pasted image is taken from the clipboard", async ({ page }) => {
  await transfer(page, "paste", "pasted.png", "image/png", b64(fx("hero/screenshot.png")));
  await expect(page.getByText("PLATE 01 / LOADED")).toBeVisible();
  await expect(page.getByText("Screenshot pasted from clipboard")).toBeVisible();
  await ready(page);
});

test("drag depth: nested dragenter/leave keeps the plate lit until the last leave", async ({ page }) => {
  const zone = page.getByTestId("dropzone");
  const ev = (t: string) => page.evaluate((t) => document.getElementById("dropZone")!.dispatchEvent(new DragEvent(t, { bubbles: true, cancelable: true, dataTransfer: new DataTransfer() })), t);
  await ev("dragenter");
  await ev("dragenter");
  await expect(zone).toHaveClass(/is-dragging/);
  await expect(page.getByText("Release to inspect on Plate 01")).toBeVisible();
  await ev("dragleave");
  await expect(zone).toHaveClass(/is-dragging/);
  await ev("dragleave");
  await expect(zone).not.toHaveClass(/is-dragging/);
});

test("validation: wrong type, over 10 MB and undecodable files are refused before any request", async ({ page }) => {
  const requests: string[] = [];
  page.on("request", (r) => r.url().includes("/v1/") && requests.push(r.url()));
  await page.getByTestId("file-input").setInputFiles({ name: "a.txt", mimeType: "text/plain", buffer: Buffer.from("hi") });
  await expect(page.getByRole("alert")).toContainText("Unsupported format. Use PNG, JPEG or WebP up to 10 MB.");
  await page.getByTestId("file-input").setInputFiles({ name: "big.png", mimeType: "image/png", buffer: Buffer.alloc(10 * 1024 * 1024 + 1) });
  await expect(page.getByRole("alert")).toContainText("exceeds 10 MB");
  await page.getByTestId("file-input").setInputFiles({ name: "bad.png", mimeType: "image/png", buffer: Buffer.from("not an image") });
  await expect(page.getByRole("alert")).toContainText("Could not decode image file");
  expect(requests).toEqual([]);
});

test("shows real progress: uploading, then detecting, then ready", async ({ page }) => {
  // twelve OCR lines keep the engine busy for a second or more: the "detecting" phase is observable
  await page.getByTestId("file-input").setInputFiles(fx("pricing-table/screenshot.png"));
  await expect(page.getByTestId("detecting")).toBeVisible();
  await expect(page.getByTestId("detecting")).toContainText("Detecting text lines…", { timeout: 20_000 });
  await ready(page);
  await expect(page.getByTestId("detecting")).toHaveCount(0);
});

test("a DPR guess is shown before analysis and the options bar sets the DPR and rendering prior", async ({ page }) => {
  await page.getByTestId("file-input").setInputFiles(fx("fresh-roboto/screenshot.png"));
  await expect(page.getByTestId("dpr-guess")).toContainText("DPR guessed 2× (2880 px wide)", { timeout: 60_000 });
  await expect(page.locator("#optionsBody")).toBeHidden();
  await page.getByTestId("dpr-guess").getByRole("button", { name: "Change" }).click();
  await expect(page.locator("#optionsBody")).toBeVisible();
  await page.getByTestId("dpr-3×").click();
  await page.getByTestId("prior-linux").click();
  await page.getByTestId("known-text").fill("Hello");
  await expect(page.locator("#optionsSummary")).toHaveText("DPR: 3× / Render: Linux / Known text set");
  await expect(page.getByTestId("dpr-3×")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("dpr-Auto").click();
  await expect(page.locator("#optionsSummary")).toContainText("DPR: Auto");
});

test("text that is too small shows the small state with Continue anyway / Choose another", async ({ page }) => {
  await page.getByTestId("file-input").setInputFiles(asset("tiny-text.png"));
  await expect(page.getByTestId("small-notice")).toContainText("smaller than 8 px", { timeout: 60_000 });
  await expect(page.getByTestId("continue-anyway")).toBeVisible();
  await expect(page.getByTestId("choose-another")).toBeVisible();
});

test("sample specimens load a real fixture and quote the engine's real result", async ({ page }) => {
  const card = page.getByTestId("sample-saas-hero");
  await expect(card).toContainText("Inter 700 / 56 px"); // fixture region-01 of the real saas-hero analysis
  await expect(page.getByTestId("sample-hero")).toContainText("Inter 600 / 63.7 px");
  await card.click();
  await expect(page.getByText("PLATE 01 / LOADED")).toBeVisible();
  await expect(page.getByText("saas-hero.png")).toBeVisible();
  await ready(page);
});

test("routing: no known text goes to region select, known text on a single line goes straight to analysis", async ({ page }) => {
  await page.getByTestId("file-input").setInputFiles(fx("pricing-table/screenshot.png"));
  await ready(page);
  await page.getByTestId("analyse").click();
  await expect(page).toHaveURL(/\/regions$/);

  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(fx("hero/screenshot.png"));
  await ready(page);
  await page.locator("#optionsToggle").click();
  await page.getByTestId("known-text").fill("Ideas into reality.");
  await page.getByTestId("analyse").click();
  await expect(page).toHaveURL(/\/analyse$/);
});

test("Replace clears Plate 01", async ({ page }) => {
  await page.getByTestId("file-input").setInputFiles(fx("hero/screenshot.png"));
  await ready(page);
  await page.getByRole("button", { name: "Replace" }).click();
  await expect(page.getByText("PLATE 01 / READY")).toBeVisible();
});
