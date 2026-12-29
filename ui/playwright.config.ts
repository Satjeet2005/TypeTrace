import { defineConfig } from "@playwright/test";

/**
 * "stories": assertions against the built Storybook (real engine fixtures, no engine needed).
 * "app": the real app on Vite (5174) + `typetrace serve` (8765); skipped when the engine is down.
 * Run: `npm run build-storybook && npx playwright test`.
 */
export default defineConfig({
  testDir: "e2e",
  testMatch: "*.spec.ts",
  timeout: 120_000,
  use: { viewport: { width: 1440, height: 900 } },
  projects: [
    { name: "stories", testMatch: "stories.spec.ts", use: { baseURL: "http://127.0.0.1:6107" } },
    { name: "app", testMatch: "app.spec.ts", use: { baseURL: "http://localhost:5174" } },
    { name: "upload", testMatch: "upload.spec.ts", use: { baseURL: "http://localhost:5174" } },
    { name: "candidates", testMatch: "candidates.spec.ts", use: { baseURL: "http://localhost:5174" } },
    { name: "result", testMatch: "result.spec.ts", use: { baseURL: "http://localhost:5174" } },
    { name: "detection", testMatch: "detection.spec.ts", use: { baseURL: "http://localhost:5174" } },
    { name: "system", testMatch: "system.spec.ts", use: { baseURL: "http://localhost:5174" } },
    { name: "developers", testMatch: "developers.spec.ts", use: { baseURL: "http://localhost:5174" } },
    { name: "landing", testMatch: "landing.spec.ts", use: { baseURL: "http://localhost:5174" } },
  ],
  webServer: [
    { command: "python3 -m http.server 6107 --bind 127.0.0.1 -d storybook-static", port: 6107, reuseExistingServer: true },
    { command: "npx vite --port 5174 --strictPort", port: 5174, reuseExistingServer: true },
  ],
});
