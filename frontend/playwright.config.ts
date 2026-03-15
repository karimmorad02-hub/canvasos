import { defineConfig, devices } from "@playwright/test";

/**
 * Playwright E2E configuration for the CanvasOS frontend.
 *
 * Assumes:
 *   • Backend running on http://127.0.0.1:4001
 *   • Frontend running on http://127.0.0.1:3001
 *
 * Run:
 *   npx playwright test
 *   npx playwright test --headed          # see the browser
 *   npx playwright show-report            # open HTML report
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,           // sequential – tests share dataset state
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: [["html", { open: "never" }], ["list"]],
  timeout: 60_000,

  use: {
    baseURL: "http://127.0.0.1:3001",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },

  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],

  /* Optionally start the frontend dev server before tests */
  // webServer: {
  //   command: "npm run dev -- -p 3001",
  //   port: 3001,
  //   reuseExistingServer: true,
  // },
});
