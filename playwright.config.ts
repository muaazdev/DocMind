import { defineConfig, devices } from "@playwright/test";

/**
 * DocMind Playwright E2E configuration.
 *
 * Assumes both services are already running (via docker compose or manually):
 *   - Frontend: http://localhost:3000
 *   - Backend:  http://localhost:8000
 *
 * Override with env vars:
 *   BASE_URL=http://localhost:3000
 *   BACKEND_URL=http://localhost:8000
 */
export default defineConfig({
  testDir: "./tests/e2e",

  // Per-test timeout: document processing can take ~60s, evaluation ~2min
  timeout: 180_000,

  // Assertion timeout
  expect: { timeout: 30_000 },

  // One retry on CI to handle transient timing issues
  retries: process.env.CI ? 1 : 0,

  // Sequential workers — tests create isolated tenants but share infrastructure
  workers: 1,

  reporter: [["html", { open: "never", outputFolder: "playwright-report" }], ["list"]],

  use: {
    baseURL: process.env.BASE_URL ?? "http://localhost:3000",
    headless: true,
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    trace: "retain-on-failure",
  },

  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
