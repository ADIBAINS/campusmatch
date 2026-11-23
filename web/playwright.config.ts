import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  timeout: 35_000,
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    launchOptions: process.env.CAMPUSMATCH_CHROMIUM ? { executablePath: process.env.CAMPUSMATCH_CHROMIUM } : {},
  },
});
