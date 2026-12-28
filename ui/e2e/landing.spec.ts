import { expect, test, type Page } from "@playwright/test";

const jump = async (page: Page, p: number) => {
  await page.evaluate((p) => {
    (window as unknown as { __still: number }).__still = 0;
    const t = document.getElementById("scrollTrack")!;
    window.scrollTo({ top: Math.round((t.offsetHeight - window.innerHeight) * p), behavior: "instant" });
  }, p);
  // the scene lerps towards the target (0.12 per frame); wait for the inline styles to settle
  await page.waitForFunction(
    () => {
      const w = window as unknown as { __prev?: string; __still?: number };
      const cur = ["loupePortal", "heroCopy", "specimenStage", "finaleCallout", "labCobalt"].map((id) => document.getElementById(id)!.style.cssText).join("|");
      w.__still = cur === w.__prev ? (w.__still ?? 0) + 1 : 0;
      w.__prev = cur;
      return (w.__still ?? 0) >= 6;
    },
    undefined,
    { polling: 100, timeout: 15_000 },
  );
};

test("scrolling through every beat raises no page errors and shows verified, engine-driven content", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto("/");
  await page.evaluate(() => document.fonts.ready);
  const root = page.getByTestId("landing");

  // hero copy: verified wording, no exactness claim
  await expect(root).toContainText("verified");
  for (const banned of ["±0.001", "pixel-exact", "Exact CSS"]) await expect(root).not.toContainText(banned);
  await expect(page.locator("#topNav")).not.toHaveAttribute("data-light", "");

  const beat = (p: number) => (p < 0.18 ? 0 : p < 0.44 ? 1 : p < 0.68 ? 2 : 3);
  for (const p of [0, 0.1, 0.18, 0.3, 0.34, 0.44, 0.56, 0.68, 0.73, 0.8, 0.84, 0.9, 0.96, 1]) {
    await jump(page, p);
    // the focus ruler marks the active beat with the long tick
    const widths = await page.$$eval(".beat-btn .beat-tick", (els) => els.map((e) => (e as HTMLElement).style.width));
    // (the lerp approaches a boundary like 0.18 from one side, so either neighbour is acceptable there)
    const active = widths.findIndex((w) => w === "20px");
    expect([beat(p - 0.003), beat(p + 0.003)], `beat tick at p=${p}`).toContain(active);
    // DESIGN.md 7.2 delta 1: the contrast flip happens after p > 0.34
    const light = await page.locator("#topNav").evaluate((e) => e.hasAttribute("data-light"));
    expect([p - 0.003 > 0.34, p + 0.003 > 0.34], `nav flip at p=${p}`).toContain(light);
  }

  // finale (p = 1): the engine's fitted values and verified CSS
  const finale = page.locator("#finaleSpecRow");
  await expect(finale).toContainText("Verified CSS");
  await expect(finale).toContainText("font-weight: 593");
  await expect(finale).toContainText("letter-spacing: -0.028em");
  await expect(finale).toContainText("verified");
  expect(Number(await page.locator("#finaleCallout").evaluate((e) => (e as HTMLElement).style.opacity))).toBeGreaterThan(0.99);

  // the fit beat ends at the engine's tracking and weight
  await jump(page, 0.68);
  await expect(page.locator("#trackingTickLabel")).toHaveText("tracking −0.028 em");
  await expect(page.locator("#stemCaliperLabel")).toContainText("/ 593");

  expect(errors).toEqual([]);
});

test("editorial strip copies real commands and links to real routes", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/");
  await jump(page, 1);
  await page.locator("#editorial-strip").scrollIntoViewIfNeeded();
  const cmds = await page.$$eval(".cmd-copy-btn", (els) => els.map((e) => (e as HTMLElement).dataset.copyCmd));
  expect(cmds).toEqual([
    "typetrace analyze hero.png --dpr 2",
    "curl -F image=@hero.png http://127.0.0.1:8765/v1/detect",
    "claude mcp add typetrace -- typetrace mcp",
  ]);
  await page.locator(".cmd-copy-btn").first().click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("typetrace analyze hero.png --dpr 2");
  await page.locator("#editorial-strip footer a[data-nav=upload]").click();
  await expect(page).toHaveURL(/\/upload$/);
});

test("leaving the landing page stops the scene and restores the document", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page.locator("html")).toHaveClass(/tt-landing-root/);
  await page.locator("#navInner [data-nav=compare]").click();
  await expect(page).toHaveURL(/\/compare$/);
  await expect(page.locator("html")).not.toHaveClass(/tt-landing-root/);
  await page.mouse.move(300, 300);
  await page.waitForTimeout(300);
  expect(errors).toEqual([]);
});
