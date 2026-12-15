import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ apiFetch: vi.fn() }));
const reads = vi.hoisted(() => ({ allLicenses: vi.fn(), regionNames: vi.fn(), kindLabels: vi.fn() }));
vi.mock("./api", async (original) => ({ ...(await original<typeof import("./api")>()), apiFetch: api.apiFetch }));
vi.mock("./scope-reads", () => reads);

import { BRANCH_CODE, branchChoices, matchesBranch, needsAttention, NO_BRANCH_FILTERS, noMasterData, type BranchProfile } from "./branch-profile";
import { loadBranch, loadBranches } from "./branches-source";
import type { AssetItem, BranchOut } from "@/types";

const profile = (code: string, change: Partial<BranchProfile> = {}): BranchProfile => ({
  id: 1, code, name: `فرع ${code}`, city: "الرياض", municipality: "أمانة الرياض", region_code: "central", region_name: "الوسطى",
  status: "active", opened_on: null, cr_number: null, areas: [], signboard_size: null, showroom_status: null, ...change,
});
const license = (id: number, branch: string, days: number, status = "active", region: string | null = "central"): AssetItem => ({
  id, kind: "balady", number: `TEST-${id}`, branch_code: branch, branch_name: branch, branch_id: 1, region_code: region,
  expiry_date: "2027-01-01", issue_date: null, days_left: days, status, open_case_id: null,
});
const branch = (id: number, code: string): BranchOut => ({ id, code, name: `فرع ${code}`, city: "جدة", municipality: null });

describe("branch filters", () => {
  const riyadh = profile("RYD-001");
  const jeddah = profile("JED-002", { city: "جدة", region_code: "western", region_name: "الغربية", status: "inactive" });

  it("region, city and status match exactly; text looks at code, name, city, municipality and region", () => {
    expect(matchesBranch(riyadh, NO_BRANCH_FILTERS)).toBe(true);
    expect(matchesBranch(jeddah, { ...NO_BRANCH_FILTERS, region: "western", city: "جدة", status: "inactive" })).toBe(true);
    expect(matchesBranch(riyadh, { ...NO_BRANCH_FILTERS, status: "inactive" })).toBe(false);
    for (const q of ["ryd", "فرع RYD", "الرياض", "أمانة", "الوسطى"]) expect(matchesBranch(riyadh, { ...NO_BRANCH_FILTERS, q })).toBe(true);
    expect(matchesBranch(riyadh, { ...NO_BRANCH_FILTERS, q: "جدة" })).toBe(false);
  });

  it("choices are the cities and regions in the list", () => {
    const choices = branchChoices([riyadh, jeddah, profile("X-1", { city: null, region_code: null, region_name: null })]);
    expect(choices.cities).toEqual(["الرياض", "جدة"]);
    expect(choices.regions.map((r) => r.code).sort()).toEqual(["central", "western"]);
  });

  it("needs attention: expired, suspended, cancelled or within 30 days", () => {
    expect([license(1, "A", -1), license(2, "A", 30), license(3, "A", 31), license(4, "A", 200, "suspended"), license(5, "A", 200, "cancelled")].map(needsAttention))
      .toEqual([true, true, false, true, true]);
  });

  it("master data is missing until one field is known; codes are checked before any request", () => {
    expect(noMasterData(profile("A"))).toBe(true);
    expect(noMasterData(profile("A", { areas: [{ label: "المعرض", square_meters: 120 }] }))).toBe(false);
    expect(["RYD-001", "a_1", "فرع 7", "B.12", "x".repeat(64)].every((c) => BRANCH_CODE.test(c))).toBe(true);
    expect(["", " A", "A ", "A/B", "A?b", "A#b", "100%", "a\nb", "x".repeat(65)].some((c) => BRANCH_CODE.test(c))).toBe(false);
  });
});

describe("interim source", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    reads.regionNames.mockResolvedValue(new Map([["central", "الوسطى"]]));
    reads.kindLabels.mockResolvedValue(new Map([["balady", "بلدي"]]));
  });

  it("counts licenses per branch, takes the region from them, and lists branches needing attention first", async () => {
    api.apiFetch.mockResolvedValue({ data: [branch(1, "B-1"), branch(2, "B-2"), branch(3, "B-3")], total: null });
    reads.allLicenses.mockResolvedValue({ rows: [license(1, "B-2", -3), license(2, "B-2", 100), license(3, "B-1", 200, "active", "west")], partial: false });
    const list = await loadBranches();
    expect(list.rows.map((r) => [r.code, r.licenses, r.attention, r.region_name])).toEqual([
      ["B-2", 2, 1, "الوسطى"], ["B-1", 1, 0, "west"], ["B-3", 0, 0, null],
    ]);
    expect(list.rows.every((r) => r.status === "active" && noMasterData(r))).toBe(true);
  });

  it("a branch outside the caller's list is null; its licenses come by branch_code", async () => {
    api.apiFetch.mockImplementation(async (path: string) =>
      path.startsWith("/assets") ? { data: [license(9, "B-1", 10)], total: 1 } : { data: [branch(1, "B-1")], total: null });
    const detail = await loadBranch("B-1");
    expect([detail?.licenses.map((l) => l.id), detail?.partial]).toEqual([[9], false]);
    expect(api.apiFetch.mock.calls.map(([path]) => path).find((path) => path.startsWith("/assets"))).toMatch(/branch_code=B-1/);
    expect(await loadBranch("B-9")).toBeNull();
  });
});
