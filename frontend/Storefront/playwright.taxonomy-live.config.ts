import { defineConfig, devices } from "@playwright/test";

// External operator-provisioned loopback services only. Never run as normal CI.
// Port 3109 must be the verified GET-only relay; port 3108 its real-data UI.
if (process.env.KARZAR_TAXONOMY_RELAY_VERIFIED !== "1") {
  throw new Error("Explicit verified local GET-only relay required (3108/3109)");
}

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/taxonomy-phase1-live-readonly.spec.ts",
  forbidOnly: true,
  workers: 1,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:3108",
    locale: "fa-IR",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
