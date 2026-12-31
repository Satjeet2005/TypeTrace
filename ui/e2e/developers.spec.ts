import { expect, test } from "@playwright/test";
import spec from "../api/openapi.json" with { type: "json" };

test("developers: endpoint table, MCP tools and field table come from the real OpenAPI / MCP source", async ({ page }) => {
  await page.goto("/developers");
  const paths = Object.entries(spec.paths).flatMap(([p, ops]) => Object.keys(ops).map((m) => `${m.toUpperCase()} ${p}`));
  await expect(page.getByTestId("endpoint-row")).toHaveCount(paths.length);
  for (const t of ["analyze_typography", "compare_typography", "explain_ambiguity"]) await expect(page.getByTestId("mcp-tools")).toContainText(t);
  await expect(page.getByTestId("install-code")).toContainText("uv sync --extra api");
  await expect(page.locator("body")).not.toContainText(/npm install|brew install|npx /);
  // live engine line: real version from /v1/health
  await expect(page.getByTestId("engine-line")).toContainText("ENGINE V0.3.0 / 127.0.0.1:8765");
  // selecting a row swaps the request/response cards
  await page.getByTestId("endpoint-row").filter({ hasText: "/v1/health" }).click();
  await expect(page.getByTestId("req-code")).toContainText("/v1/health");
  await expect(page.getByTestId("res-code")).toContainText('"index_families"');
  // field filter
  const all = await page.getByTestId("schema-row").count();
  await page.getByRole("tab", { name: /Parameters/ }).click();
  expect(await page.getByTestId("schema-row").count()).toBeLessThan(all);
});

test("benchmark: until a bench report exists it shows 'not run yet' and is not in the navigation", async ({ page }) => {
  await page.goto("/benchmark");
  await expect(page.getByTestId("benchmark-empty")).toContainText("No frozen evaluation");
  await expect(page.getByRole("link", { name: "Benchmark", exact: true })).toHaveCount(0);
  await page.goto("/developers");
  await expect(page.getByRole("link", { name: "Benchmark", exact: true })).toHaveCount(0);
});
