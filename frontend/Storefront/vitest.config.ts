import path from "node:path";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "happy-dom",
    include: ["src/**/*.{test,spec}.{ts,tsx}"],
    globals: false,
    env: {
      // Opt-in live contract must never augment API categories with mock plan stubs.
      NEXT_PUBLIC_USE_MOCK: process.env.RUN_READONLY_LIVE_CONTRACT === "1" ? "false" : "true",
      NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:8000/api/v1",
    },
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
      "server-only": path.resolve(__dirname, "./src/test-utils/server-only-stub.ts"),
    },
  },
});
