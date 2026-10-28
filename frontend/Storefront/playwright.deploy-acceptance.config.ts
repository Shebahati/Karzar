import { defineConfig, devices } from "@playwright/test";

/**
 * Post-deploy acceptance against a running shop (loopback or public).
 * No webServer — set SHOP_BASE=http://127.0.0.1:3000 on VPS after swap.
 */
export default defineConfig({
  testDir: "./e2e",
  testMatch: "dasqua-shop-deploy-acceptance.spec.ts",
  fullyParallel: false,
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 45_000 },
  use: {
    baseURL: process.env.SHOP_BASE ?? "http://127.0.0.1:3000",
    locale: "fa-IR",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
