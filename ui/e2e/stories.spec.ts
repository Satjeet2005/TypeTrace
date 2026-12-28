import { expect, test, type Page } from "@playwright/test";

const errors = new WeakMap<Page, string[]>();
test.beforeEach(({ page }) => {
  const list: string[] = [];
  errors.set(page, list);
  page.on("pageerror", (e) => list.push(e.message));
});
test.afterEach(({ page }) => {
  expect(errors.get(page), "uncaught page errors").toEqual([]);
});
const story = async (page: Page, id: string) => {
  await page.goto(`/iframe.html?id=${id}&viewMode=story`);
  await page.waitForSelector("#storybook-root > *", { state: "attached" });
};
const warnings = async (page: Page) => {
  await page.locator("[data-testid=warnings]").waitFor();
  return page.locator("[data-testid=warnings] [data-warning]").evaluateAll((els) => els.map((e) => e.getAttribute("data-warning")));
};

test.describe("verdict states (A1-A4)", () => {
  test("A1 match", async ({ page }) => {
    await story(page, "result--a-1-match");
    await expect(page.locator("[data-verdict=match]").first()).toBeVisible();
    await expect(page.getByTestId("verdict-stamp")).toHaveText("SPECIMEN MATCH");
  });
  test("A2 equivalent set lists members on expand", async ({ page }) => {
    await story(page, "result--a-2-equivalent");
    await expect(page.locator("[data-verdict=equivalent_set]").first()).toBeVisible();
    const members = page.getByTestId("equivalent-members");
    if (await members.count()) {
      await members.locator("summary").click();
      expect(await members.locator("li").count()).toBeGreaterThan(1);
    }
  });
  test("A3 approximate copy is a best guess, not 'not in the index'", async ({ page }) => {
    await story(page, "result--a-3-approximate");
    await expect(page.locator("[data-verdict=approximate]").first()).toBeVisible();
    await expect(page.getByTestId("verdict-explain")).toContainText("Best guess");
    await expect(page.getByTestId("verdict-explain")).not.toContainText("index");
  });
  test("A4 unknown says not in index and offers the alternative", async ({ page }) => {
    await story(page, "result--a-4-unknown");
    await expect(page.locator("[data-verdict=unknown]").first()).toBeVisible();
    await expect(page.getByTestId("verdict-stamp")).toHaveText("NOT IN INDEX");
  });
});

test.describe("parameters (B) and warnings (C)", () => {
  test("variable weight shows CSS weight and exact axis value side by side", async ({ page }) => {
    await story(page, "result--b-variable-weight");
    const row = page.getByTestId("parameters").locator("div", { hasText: "Weight" }).first();
    await expect(row).toContainText(/\d00/);
    await expect(row).toContainText(/wght \d+/);
  });
  test("DPR guessed notice carries the evidence and the control", async ({ page }) => {
    await story(page, "result--c-dpr-guessed");
    expect(await warnings(page)).toContain("dpr_guessed");
    await expect(page.locator("[data-warning=dpr_guessed]")).toContainText("2880 px wide");
    await expect(page.locator("[data-warning=dpr_guessed] [data-dpr]")).toHaveCount(3);
  });
  test("DPR assumed notice", async ({ page }) => {
    await story(page, "result--c-dpr-assumed");
    expect(await warnings(page)).toContain("dpr_assumed");
  });
  test("small / short input flags the size as a range", async ({ page }) => {
    await story(page, "result--c-size-and-tracking-unresolvable");
    expect(await warnings(page)).toContain("size_unresolvable");
  });
  test("at most 3 notices, the rest behind '+N more'", async ({ page }) => {
    await story(page, "result--c-many-warnings");
    expect((await warnings(page)).length).toBeLessThanOrEqual(3);
    await expect(page.getByRole("button", { name: /\+\d+ more/ })).toBeVisible();
  });
});

test.describe("region select, analysis, compare, system", () => {
  test("region select counts the included lines and exposes the style filter", async ({ page }) => {
    await story(page, "screens--region-select-default");
    await page.getByTestId("region-row").first().waitFor();
    const n = await page.getByTestId("region-row").count();
    await expect(page.getByTestId("region-summary")).toContainText(`${n} line`);
    await story(page, "screens--region-select-pricing-table");
    await page.getByTestId("region-row").first().waitFor();
    expect(await page.getByTestId("region-row").count()).toBeGreaterThan(4);
  });
  test("a skipped line cannot be included", async ({ page }) => {
    await story(page, "screens--region-select-skipped-line");
    await expect(page.getByRole("checkbox", { name: "Include line 1" })).toBeDisabled();
  });
  test("analysis stages follow the trace", async ({ page }) => {
    await story(page, "screens--analyse-mid-fit");
    await expect(page.locator("[data-stage=preprocess]")).toHaveAttribute("data-state", "done");
    await expect(page.locator("[data-stage=full_line]")).toHaveAttribute("data-state", "todo");
    await story(page, "screens--analyse-slow");
    await expect(page.getByTestId("slow")).toBeVisible();
    await story(page, "screens--analyse-error");
    await expect(page.getByTestId("analyse-error")).toContainText("a1b2c3d4e5f6");
    await story(page, "screens--analyse-cancelled");
    await expect(page.locator("[data-testid=analyse]")).toHaveAttribute("data-status", "cancelled");
  });
  test("compare: fixes are ranked by impact, statuses colour the boxes", async ({ page }) => {
    await story(page, "compare-mode-and-landing--compare-result");
    const impacts = await page.locator("[data-testid=fix-table] tbody tr").evaluateAll((rows) => rows.map((r) => Number(r.getAttribute("data-impact"))));
    expect(impacts.length).toBeGreaterThan(0);
    expect([...impacts].sort((a, b) => b - a)).toEqual(impacts);
    expect(await page.locator("[data-testid=compare-box][data-status]").count()).toBeGreaterThan(0);
  });
  test("landing shows the real engine CSS for the hero phrase", async ({ page }) => {
    await story(page, "compare-mode-and-landing--landing-page");
    // the landing is the ported prototype scene; its CSS panel is engine-driven (hero fixture: Inter 593, -0.028 em)
    await expect(page.getByTestId("landing")).toContainText("letter-spacing");
    await expect(page.getByTestId("landing")).not.toContainText("±0.001");
  });
  test("system states", async ({ page }) => {
    await story(page, "system-states-g--offline");
    await expect(page.getByTestId("engine-offline")).toContainText("typetrace serve");
    await story(page, "system-states-g--request-failed");
    await expect(page.getByTestId("error-dialog")).toContainText("a1b2c3d4e5f6");
  });
});
