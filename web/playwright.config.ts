/**
 * The demo-path smoke test (e2e/), against a running local dev stack only: Keycloak, the API
 * and the built web app (skill `demo-setup`). It is not part of `pnpm test` (vitest reads
 * src/ only) and not run in CI, which has no Keycloak or demo data.
 *
 * The demo users' password is the existing KC_DEMO_PASSWORD: from the process env, or from
 * the repository's .env when the process does not have it. It is never printed, and traces,
 * screenshots and videos stay off so that no typed value is written to disk.
 */
import { existsSync } from "node:fs";

import { defineConfig, devices } from "@playwright/test";

if (!process.env.KC_DEMO_PASSWORD && existsSync("../.env")) process.loadEnvFile("../.env");

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 90_000,
  expect: { timeout: 20_000 },
  reporter: "list",
  use: {
    // The only origin the local Keycloak client (balady-web) accepts redirects back to.
    baseURL: "http://localhost:3000",
    locale: "ar-SA",
    timezoneId: "Asia/Riyadh",
    trace: "off",
    screenshot: "off",
    video: "off",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
