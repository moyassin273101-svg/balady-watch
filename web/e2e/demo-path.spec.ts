/**
 * Smoke test of the demo path on the local dev stack (playwright.config.ts): sign in →
 * dashboard KPIs → a license → its open case → the timeline → the calendar on this month.
 * Demo data only (the seed's @deraah.test users and licenses); nothing is changed.
 */
import { expect, test, type Page } from "@playwright/test";

import ar from "../src/i18n/ar.json";
import { formatMonth, riyadhToday } from "../src/lib/datetime";

/** A demo user (docs/DEMO_SCRIPT.md) who can read every screen of the path. */
const USER = process.env.SMOKE_USER ?? "admin@deraah.test";
/** The bands whose licenses usually have an open renewal case, most likely first. */
const CASE_BANDS = ["in_renewal", "d0_30", "d31_60", "d61_90", "expired"];
/** Licenses tried per band before moving on. */
const TRIES = 5;

function demoPassword(): string {
  const password = process.env.KC_DEMO_PASSWORD;
  if (!password) throw new Error("KC_DEMO_PASSWORD is not set (process env or the repository's .env).");
  return password;
}

async function signIn(page: Page): Promise<void> {
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: ar.auth.title })).toBeVisible();
  await page.getByRole("button", { name: ar.auth.login, exact: true }).click();
  // Keycloak's login form (realm "deraah", default theme ids).
  await page.locator("#username").fill(USER);
  // Not `fill`: a failed fill writes its value into the error's call log. An `evaluate`
  // argument never appears in Playwright's logs or errors, so the password is never printed.
  const password = page.locator("#password");
  await password.waitFor();
  await password.evaluate((input, value) => {
    (input as HTMLInputElement).value = value;
  }, demoPassword());
  await page.locator("#kc-login").click();
  await page.waitForURL(/\/dashboard(\?|$)/);
}

/** The first license (in the bands above) whose page links to an open case; null if none. */
async function licenseWithCase(page: Page): Promise<string | null> {
  const openCase = page.getByRole("link", { name: ar.assetPage.openCase });
  for (const band of CASE_BANDS) {
    await page.goto(`/assets?band=${band}`);
    const links = page.locator(`a[title="${ar.assets.open}"]`);
    await links.first().waitFor({ timeout: 10_000 }).catch(() => undefined);
    const hrefs = (await links.evaluateAll((as) => as.map((a) => a.getAttribute("href")))).slice(0, TRIES);
    for (const href of hrefs) {
      if (!href) continue;
      await page.goto(href);
      if (await openCase.waitFor({ timeout: 8_000 }).then(() => true, () => false)) return href;
    }
  }
  return null;
}

test("demo path: sign in, dashboard, license, case, timeline, calendar", async ({ page }) => {
  await test.step("the sign-in page loads and the demo user signs in", () => signIn(page));

  await test.step("the dashboard shows its KPI cards with numbers", async () => {
    const cards = page.locator('a[href*="band="]').filter({ has: page.locator("p.tabular-nums") });
    await expect(cards.first()).toBeVisible();
    expect(await cards.count()).toBeGreaterThanOrEqual(8);
    await expect(cards.first().locator("p").first()).toHaveText(/^\d+$/);
  });

  await test.step("a license opens, then its renewal case", async () => {
    const license = await licenseWithCase(page);
    expect(license, "no demo license with an open case: run `python cli.py demo-seed --yes`").not.toBeNull();
    await page.getByRole("link", { name: ar.assetPage.openCase }).click();
    await page.waitForURL(/\/cases\/\d+/);
  });

  await test.step("the case timeline renders its steps", async () => {
    // The section that holds the heading (the page's outer section holds it too).
    const timeline = page.getByRole("heading", { name: ar.caseDetail.timeline }).locator("xpath=ancestor::section[1]");
    await expect(timeline).toBeVisible();
    expect(await timeline.locator("ol > li").count()).toBeGreaterThan(0);
  });

  await test.step("the calendar opens on this month (Riyadh), asked for by its range", async () => {
    const today = riyadhToday(new Date());
    const [year, month] = [Number(today.slice(0, 4)), Number(today.slice(5, 7))];
    await openMonth(page, "/calendar", year, month);
  });

  await test.step("a past month opens the same way", () => openMonth(page, "/calendar?month=2025-02", 2025, 2));
});

/** Opens the calendar and checks the grid's month and the GET /assets range it asked for. */
async function openMonth(page: Page, path: string, year: number, month: number): Promise<void> {
  const mm = String(month).padStart(2, "0");
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const asked = page.waitForRequest((r) => /\/api\/v1\/assets\?/.test(r.url()) && r.url().includes("expires_from="));
  await page.goto(path);
  const query = new URL((await asked).url()).searchParams;
  expect(query.get("expires_from")).toBe(`${year}-${mm}-01`);
  expect(query.get("expires_to")).toBe(`${year}-${mm}-${last}`);
  const label = ar.calendar.gridLabel.replace("{{month}}", formatMonth(year, month));
  await expect(page.getByRole("grid", { name: label })).toBeVisible();
  // No error state (it always offers «إعادة المحاولة»).
  await expect(page.getByRole("button", { name: ar.app.retry })).toHaveCount(0);
}
