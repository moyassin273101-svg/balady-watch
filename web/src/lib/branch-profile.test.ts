import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ apiFetch: vi.fn() }));
vi.mock("./api", async (original) => ({ ...(await original<typeof import("./api")>()), apiFetch: api.apiFetch }));

import {
  attentionOf, branchChoices, masterField, matchesBranch, needsAttention, NO_BRANCH_FILTERS, noMasterData, scopeKey, statusOf, type BranchView,
} from "./branch-profile";
import { loadBranch, loadBranches } from "./branches-api";
import { ApiError } from "./api";
import type { AssetItem, BranchDetail, GrantOut } from "@/types";

const detail = (id: number, code: string, change: Partial<BranchDetail> = {}): BranchDetail => ({
  id, code, name: `فرع ${code}`, city: "الرياض", municipality: "أمانة الرياض", region_id: 1, is_active: true, attributes: null, ...change,
});
const view = (code: string, change: Partial<BranchView> = {}): BranchView => ({ ...detail(1, code), region: { code: "central", name: "الوسطى" }, ...change });
const license = (id: number, days: number, status = "active"): AssetItem => ({
  id, kind: "balady", number: `TEST-${id}`, branch_code: "B-1", branch_name: "B-1", branch_id: 1, region_code: "central",
  expiry_date: "2027-01-01", issue_date: null, days_left: days, status, open_case_id: null,
});
const counts = (expired: number, valid: number) => ({ suspended: 0, cancelled: 0, expired, in_renewal: 0, d0_30: 1, d31_60: 0, d61_90: 0, valid });

describe("branch filters", () => {
  const riyadh = view("RYD-001");
  const jeddah = view("JED-002", { city: "جدة", region: { code: "western", name: "الغربية" }, is_active: false });

  it("region, city and status match exactly; text looks at code, name, city, municipality and region", () => {
    expect(matchesBranch(riyadh, NO_BRANCH_FILTERS)).toBe(true);
    expect(matchesBranch(jeddah, { ...NO_BRANCH_FILTERS, region: "western", city: "جدة", status: "inactive" })).toBe(true);
    expect(matchesBranch(riyadh, { ...NO_BRANCH_FILTERS, status: "inactive" })).toBe(false);
    for (const q of ["ryd", "فرع RYD", "الرياض", "أمانة", "الوسطى"]) expect(matchesBranch(riyadh, { ...NO_BRANCH_FILTERS, q })).toBe(true);
    expect(matchesBranch(riyadh, { ...NO_BRANCH_FILTERS, q: "جدة" })).toBe(false);
  });

  it("choices are the cities and regions in the list; the status comes from is_active", () => {
    const choices = branchChoices([riyadh, jeddah, view("X-1", { city: null, region: null })]);
    expect(choices.cities).toEqual(["الرياض", "جدة"]);
    expect(choices.regions.map((r) => r.code).sort()).toEqual(["central", "western"]);
    expect([statusOf(riyadh), statusOf(jeddah)]).toEqual(["active", "inactive"]);
  });

  it("needs attention: expired, suspended, cancelled or within 30 days", () => {
    expect([license(1, -1), license(2, 30), license(3, 31), license(4, 200, "suspended"), license(5, 200, "cancelled")].map(needsAttention))
      .toEqual([true, true, false, true, true]);
    expect(attentionOf(counts(2, 5))).toBe(3);
  });

  it("master-sheet fields come from attributes; blank is unknown", () => {
    expect(noMasterData(detail(1, "A"))).toBe(true);
    expect(noMasterData(detail(1, "A", { attributes: { cr_number: "  " } }))).toBe(true);
    const sheet = detail(1, "A", { attributes: { opening_date: "2020-05-01", signboard_size: " 12 × 2 " } });
    expect([noMasterData(sheet), masterField(sheet, "signboard_size"), masterField(sheet, "cr_number")]).toEqual([false, "12 × 2", null]);
  });
});

describe("the reload key", () => {
  const grant = (scope_code: string): GrantOut => ({ id: 1, role: "regional_manager", scope_type: "region", scope_code, orphaned: false });
  const user = { id: 3, roles: [grant("central")], permissions: ["branches:read"] };

  it("changes with the user, the grants and the permissions", () => {
    const keys = [user, { ...user, id: 4 }, { ...user, roles: [grant("western")] }, { ...user, permissions: ["branches:read", "assets:read"] }].map(scopeKey);
    expect(new Set(keys).size).toBe(4);
    expect([scopeKey(null), scopeKey({ ...user, permissions: [...user.permissions] })]).toEqual(["", keys[0]]);
  });
});

describe("branches API", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    api.apiFetch.mockImplementation(async (path: string) => {
      if (path.startsWith("/branches/details")) {
        return { data: [detail(1, "B-1"), detail(2, "B-2", { region_id: 2 }), detail(3, "B-3", { is_active: false, region_id: 9 })] };
      }
      if (path === "/branches") return { data: [{ id: 1, code: "B-1", name: "", city: null, municipality: null, region: { id: 2, code: "west", name: "الغربية" } }] };
      if (path === "/regions") throw new ApiError(403, "no");
      if (path === "/dashboard/licenses") {
        return { data: { by_branch: [{ branch_id: 1, key: "B-1", label: "", region_code: "central", counts: counts(0, 4), total: 5 }, { branch_id: 2, key: "B-2", label: "", region_code: "west", counts: counts(2, 0), total: 3 }] } };
      }
      if (path === "/branches/7") throw new ApiError(404, "not found");
      if (path.startsWith("/branches/")) return { data: detail(1, "A#B") };
      if (path.startsWith("/assets")) return { data: [license(9, 10)], total: 1 };
      if (path === "/asset-kinds") return { data: [{ key: "balady", label_ar: "بلدي" }] };
      throw new Error(path);
    });
  });

  it("lists closed branches too: open ones first by attention; a closed one has no counts; region names without regions:read", async () => {
    const rows = await loadBranches();
    expect(api.apiFetch.mock.calls.map(([path]) => path)).toContain("/branches/details?include_inactive=true");
    expect(rows.map((r) => [r.code, r.licenses, r.attention, r.region?.name ?? null])).toEqual([
      ["B-2", 3, 3, "الغربية"], ["B-1", 5, 1, null], ["B-3", null, null, null],
    ]);
  });

  it("only a 403 on GET /regions is passed over; any other failure is the screen's error", async () => {
    const fallback = api.apiFetch.getMockImplementation()!;
    api.apiFetch.mockImplementation(async (path: string) => {
      if (path === "/regions") throw new ApiError(500, "خطأ في الخادم");
      return fallback(path);
    });
    await expect(loadBranches()).rejects.toMatchObject({ status: 500 });
  });

  it("one branch by id, its licenses by its code (any code the API holds, A#B included); 404 is null", async () => {
    const page = await loadBranch(1);
    expect([page?.branch.code, page?.licenses.map((l) => l.id), page?.partial, page?.kinds.get("balady")]).toEqual(["A#B", [9], false, "بلدي"]);
    expect(api.apiFetch.mock.calls.map(([path]) => path).find((path) => path.startsWith("/assets"))).toMatch(/branch_code=A%23B/);
    expect(await loadBranch(7)).toBeNull();
  });
});
