import { describe, expect, it } from "vitest";

import { actionPage, rankedActions } from "./dashboard-source";
import { bandFilters, bandHref, bandOf, byUrgency, CARD_ORDER, emptyCounts, isBand, LICENSE_BANDS, percentOf, type CountsGroup } from "./license-dashboard";
import ar from "@/i18n/ar.json";
import type { AssetItem } from "@/types";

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

  it("every band has a card, a label and an assets-list filter", () => {
    expect([...CARD_ORDER].sort()).toEqual([...LICENSE_BANDS].sort());
    for (const band of LICENSE_BANDS) {
      expect((ar.licenseDashboard.bands as Record<string, string>)[band]).toBeTruthy();
      expect(bandFilters(band).length).toBeGreaterThan(0);
      expect(isBand(band)).toBe(true);
    }
    expect([isBand("x"), isBand(null), isBand("__proto__")]).toEqual([false, false, false]);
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

  it("a card leads to the assets list with its band and region", () => {
    expect(bandHref("d0_30")).toBe("/assets?band=d0_30");
    expect(bandHref("expired", "R1")).toBe("/assets?band=expired&region=R1");
    expect(bandHref("expired", "-")).toBe("/assets?band=expired");
  });
});

describe("the action list", () => {
  const kinds = new Map([["balady", "رخصة بلدي"]]);
  it("keeps what needs a person, ranked by reason then days left", () => {
    const rows = [row(1, 200), row(2, 20, "active", 9), row(3, 25), row(4, -3, "active", 7), row(5, -10), row(6, 5, "suspended"), row(7, 50, "cancelled"), row(8, 10)];
    const ranked = rankedActions(rows, kinds);
    expect(ranked.map((item) => [item.asset_id, item.reason])).toEqual([
      [5, "expired_no_case"], [8, "expiring_no_case"], [3, "expiring_no_case"], [6, "suspended"], [7, "cancelled"], [4, "expired_in_case"],
    ]);
    expect(ranked[0].kind_label).toBe("رخصة بلدي");
    expect(ranked.at(-1)?.case_id).toBe(7);
  });

  it("pages of ten", () => {
    const rows = Array.from({ length: 23 }, (_, i) => row(i + 1, -1 - i));
    const all = rankedActions(rows, kinds);
    expect([actionPage(all, 1).items.length, actionPage(all, 3).items.length, actionPage(all, 3).total]).toEqual([10, 3, 23]);
  });
});
