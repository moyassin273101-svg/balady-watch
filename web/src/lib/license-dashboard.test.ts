import { describe, expect, it } from "vitest";

import {
  actionHref, bandHref, bandOf, byUrgency, CARD_GRID_ORDER, CARD_ORDER, dashboardQuery, isBand, isTaskReason, LICENSE_BANDS, NO_REGION, percentOf, regionParam,
} from "./license-dashboard";
import ar from "@/i18n/ar.json";
import type { ActionReason, AssetItem, BandCounts, CountsGroup } from "@/types";

const emptyCounts = (): BandCounts => ({ suspended: 0, cancelled: 0, expired: 0, in_renewal: 0, d0_30: 0, d31_60: 0, d61_90: 0, valid: 0 });

const row = (id: number, days_left: number, status = "active", open_case_id: number | null = null): AssetItem => ({
  id, days_left, status, open_case_id, kind: "balady", number: `TEST-${id}`, branch_code: "TST-1", branch_name: "فرع اختبار",
  branch_id: 1, region_code: "R1", expiry_date: "2027-01-01", issue_date: null,
});

describe("one band per license", () => {
  it.each([
    ["suspended wins over the dates", row(1, -5, "suspended"), "suspended"],
    ["cancelled wins over the dates", row(2, 10, "cancelled"), "cancelled"],
    ["past expiry", row(3, -1), "expired"],
    ["expired status", row(4, 40, "expired"), "expired"],
    ["today", row(5, 0), "d0_30"],
    ["30 days", row(6, 30), "d0_30"],
    ["31 days", row(7, 31), "d31_60"],
    ["60 days", row(8, 60, "renewing"), "d31_60"],
    ["61 days", row(9, 61), "d61_90"],
    ["90 days", row(10, 90), "d61_90"],
    ["91 days", row(11, 91), "valid"],
  ])("%s", (_name, license, band) => {
    expect(bandOf(license)).toBe(band);
  });

  it("every band has a card and a label", () => {
    expect([...CARD_ORDER].sort()).toEqual([...LICENSE_BANDS].sort());
    for (const band of LICENSE_BANDS) {
      expect((ar.licenseDashboard.bands as Record<string, string>)[band]).toBeTruthy();
      expect(isBand(band)).toBe(true);
    }
    expect([isBand("x"), isBand(null), isBand("__proto__")]).toEqual([false, false, false]);
  });

  it("lays the cards out most urgent first, every band once", () => {
    expect(CARD_GRID_ORDER).toEqual(["expired", "d0_30", "d31_60", "d61_90", "in_renewal", "suspended", "cancelled", "valid"]);
    expect([...CARD_GRID_ORDER].sort()).toEqual([...LICENSE_BANDS].sort());
  });
});

describe("numbers and order", () => {
  it("percent of the total, 0 for an empty total", () => {
    expect([percentOf(1, 3), percentOf(2, 3), percentOf(0, 0)]).toEqual([33, 67, 0]);
  });

  it("regions sort with the most urgent first", () => {
    const group = (key: string, change: Partial<Record<string, number>>): CountsGroup => {
      const counts = { ...emptyCounts(), ...change };
      return { key, label: key, counts, total: Object.values(counts).reduce((a, b) => a + b, 0) };
    };
    const calm = group("calm", { valid: 50 });
    const late = group("late", { expired: 2, valid: 1 });
    const blocked = group("blocked", { suspended: 3 });
    expect([calm, blocked, late].sort(byUrgency).map((g) => g.key)).toEqual(["late", "blocked", "calm"]);
  });

  it("a card leads to the assets list with its band and region, «بدون منطقة» included", () => {
    expect(bandHref("d0_30")).toBe("/assets?band=d0_30");
    expect(bandHref("expired", "R1")).toBe("/assets?band=expired&region=R1");
    expect(bandHref("expired", NO_REGION)).toBe("/assets?band=expired&region=-");
  });
});

describe("the region in the address bar", () => {
  it("keeps what the API accepts, «بدون منطقة» included", () => {
    expect([regionParam("RYD"), regionParam("-"), regionParam("east_1")]).toEqual(["RYD", "-", "east_1"]);
  });

  it("drops anything else", () => {
    expect([regionParam(null), regionParam(""), regionParam("a b"), regionParam("x/y"), regionParam("R".repeat(33))]).toEqual([null, null, null, null, null]);
  });

  it("dashboard queries carry the region and the paging", () => {
    expect(dashboardQuery(null)).toBe("");
    expect(dashboardQuery("-")).toBe("?region=-");
    expect(dashboardQuery("R1", { limit: 10, offset: 20 })).toBe("?region=R1&limit=10&offset=20");
  });
});

describe("the action list", () => {
  const item = (type: "case" | "asset", id: number) => ({ target: { type, id }, branch_code: "TST-1", kind: "balady" });

  it("an item opens its target: the case, else the license", () => {
    expect(actionHref(item("case", 7))).toBe("/cases/7");
    expect(actionHref(item("asset", 12))).toBe("/assets/12?branch=TST-1&kind=balady");
  });

  it("every reason has an Arabic label; task reasons show the due time", () => {
    const reasons: ActionReason[] = ["expired_no_case", "expiring_no_case", "suspended", "cancelled", "overdue_task", "waiting_on_person", "expired_in_case"];
    for (const reason of reasons) expect((ar.licenseDashboard.reasons as Record<string, string>)[reason]).toBeTruthy();
    expect(reasons.filter(isTaskReason)).toEqual(["overdue_task", "waiting_on_person"]);
  });
});
