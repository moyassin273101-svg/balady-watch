import { describe, expect, it } from "vitest";

import ar from "@/i18n/ar.json";

import { ASSET_STATUSES, FILTER_STATUSES, assetStatusClass } from "./asset-status";

const labels = ar.assets.assetStatus as Record<string, string>;

describe("the asset status filter", () => {
  it("offers in_renewal and leaves out the old renewing", () => {
    expect(FILTER_STATUSES).toEqual(["active", "in_renewal", "expired", "suspended", "cancelled"]);
  });

  it("shows every label once", () => {
    const shown = FILTER_STATUSES.map((status) => labels[status]);
    expect(shown.every(Boolean)).toBe(true);
    expect(new Set(shown).size).toBe(shown.length);
  });

  it("still labels and colours an old renewing row", () => {
    expect(ASSET_STATUSES).toContain("renewing");
    expect(labels.renewing).toBe("قيد التجديد");
    expect(assetStatusClass("renewing")).toBe(assetStatusClass("in_renewal"));
  });
});
