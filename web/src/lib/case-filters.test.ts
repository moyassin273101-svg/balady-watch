import { describe, expect, it } from "vitest";

import { NO_CASE_FILTER, buildCaseFilters } from "./case-filters";

describe("buildCaseFilters", () => {
  it("sends nothing when no filter is picked", () => {
    expect(buildCaseFilters(NO_CASE_FILTER)).toEqual([]);
  });

  it("maps each filter to the API's query parameter", () => {
    expect(buildCaseFilters({ state: "escalated", branch: "RYD-001", kind: "balady" })).toEqual([
      { field: "state", operator: "eq", value: "escalated" },
      { field: "branch_code", operator: "eq", value: "RYD-001" },
      { field: "asset_kind", operator: "eq", value: "balady" },
    ]);
  });

  it("drops a state or kind the API does not know", () => {
    expect(buildCaseFilters({ state: "done", branch: "all", kind: "contract" })).toEqual([]);
    expect(buildCaseFilters({ state: "all", branch: " ", kind: "all" })).toEqual([]);
  });
});
