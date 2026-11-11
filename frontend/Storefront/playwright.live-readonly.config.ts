import { defineConfig, devices } from "@playwright/test";

/**
 * Local READ-ONLY browser integration against real public API data.
 * No production DB writes: browser receives API data via GET-only localhost relay.
 * Production CORS/auth behavior is NOT validated by this configuration.
 *
 * Run: npx playwright test -c playwright.live-readonly.config.ts
 */
export default defineConfig({
  testDir: "./e2e",
  testMatch: "taxonomy-phase1-live-readonly.spec.ts",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  timeout: 90_000,
  use: {
    baseURL: "http://127.0.0.1:3108",
    locale: "fa-IR",
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: "node scripts/playwright-live-readonly-proxy.mjs",
      url: "http://127.0.0.1:3109/health",
      reuseExistingServer: false,
      timeout: 20_000,
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1 --port 3108",
      url: "http://127.0.0.1:3108",
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        ...process.env,
        NEXT_PUBLIC_USE_MOCK: "false",
        NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:3109/api/v1",
        NEXT_PUBLIC_SITE_URL: "http://127.0.0.1:3108",
        NEXT_PUBLIC_SEO_INDEXABLE: "false",
        NEXT_PUBLIC_GA_MEASUREMENT_ID: "",
        NEXT_PUBLIC_GTM_ID: "",
        HERO_STOREFRONT_API_READ: "0",
      },
    },
  ],
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
