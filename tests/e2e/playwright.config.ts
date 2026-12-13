import { defineConfig, devices } from "@playwright/test";

/**
 * The servers are owned by `harness/run_harness.py`, not by Playwright: the
 * stack needs a temporary sqlite file, a generated identity-forward secret and
 * an ordered startup, none of which fit a `webServer` entry. Run the suite
 * through `node run-e2e.mjs` (or `npm run governance:e2e` in packages/console).
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:18090";
const artifacts = process.env.E2E_ARTIFACTS_DIR ?? ".artifacts";

export default defineConfig({
  testDir: "./specs",
  outputDir: `${artifacts}/test-results`,
  // The stub's call counters are global, so two specs counting native writes
  // at the same time would be counting each other's.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [
    ["list"],
    ["json", { outputFile: `${artifacts}/playwright-report.json` }],
  ],
  use: {
    baseURL,
    // i18n detection reads the browser language first; pinning it keeps the
    // assertions on the English strings the specs were written against.
    locale: "en-US",
    timezoneId: "UTC",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
