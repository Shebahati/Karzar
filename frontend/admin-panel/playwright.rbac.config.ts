import { defineConfig, devices } from "@playwright/test";

const api = "http://127.0.0.1:8000/api/v1";
if (
  process.env.GITHUB_ACTIONS !== "true" ||
  process.env.RUNNER_ENVIRONMENT !== "github-hosted" ||
  process.env.NEXT_PUBLIC_API_BASE_URL !== api ||
  process.env.NEXT_PUBLIC_USE_MOCK !== "false"
) {
  throw new Error("RBAC browser rehearsal requires isolated GitHub-hosted CI");
}

export default defineConfig({
  testDir: "./e2e-rbac",
  timeout: 240_000,
  expect: { timeout: 30_000 },
  workers: 1,
  retries: 0,
  reporter: "line",
  use: {
    baseURL: "http://127.0.0.1:3001",
    trace: "off",
    screenshot: "off",
    video: "off",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npm run dev -- --port 3001 --hostname 127.0.0.1",
    url: "http://127.0.0.1:3001/login",
    reuseExistingServer: false,
    timeout: 180_000,
  },
});
