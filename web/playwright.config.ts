import { defineConfig, devices } from "@playwright/test";
import fs from "node:fs";

// Runs against `vite preview` (production build) + the API on an isolated E2E database
// loaded by backend/scripts/load_e2e_fixtures.py. See docs/TESTING.md.
const chromium = process.env.PW_CHROMIUM ?? (fs.existsSync("/opt/pw-browsers/chromium") ? "/opt/pw-browsers/chromium" : undefined);
export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  timeout: 45_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"], ["html", { open: "never" }]],
  use: { baseURL: process.env.E2E_BASE_URL ?? "http://localhost:4173", trace: "off", screenshot: "only-on-failure", launchOptions: chromium ? { executablePath: chromium } : {} },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], launchOptions: chromium ? { executablePath: chromium } : {} }, testIgnore: /mobile\.spec/ },
    { name: "mobile", use: { ...devices["Pixel 7"], launchOptions: chromium ? { executablePath: chromium } : {} }, testMatch: /mobile\.spec/ },
  ],
});
