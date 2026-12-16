import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ apiFetch: vi.fn() }));
vi.mock("./api", async (original) => ({ ...(await original<typeof import("./api")>()), apiFetch: api.apiFetch }));

import { ApiError } from "./api";
import { importFailure } from "./license-import";
import { commitMaster, firstFilter, matchesMasterFilter, MASTER_PAGE_SIZE, pageOfMasterRows, previewMaster } from "./master-import";
import type { MasterImportLicense, MasterImportRow } from "@/types";

const license = (change: Partial<MasterImportLicense> = {}): MasterImportLicense => ({
  kind: "balady", number: "TEST-1", expiry_date: "2027-01-01", action: "new_license", status: "active", hijri_only: false, reasons: [], warnings: [], ...change,
});
const row = (n: number, change: Partial<MasterImportRow> = {}): MasterImportRow => ({
  row: n, code: `B-${n}`, name: "فرع", city: null, region_code: null, valid: true, branch_action: "create", branch_changes: [], reasons: [], warnings: [], licenses: [license()], ...change,
});
const counts = (invalid: number, hijri: number) => ({ invalid, licenses_hijri_only: hijri });

beforeEach(() => vi.resetAllMocks());

describe("rows of the preview", () => {
  const rows = [
    row(2),
    row(3, { valid: false, branch_action: null, reasons: ["رمز الفرع فارغ"] }),
    row(4, { branch_action: "update", licenses: [license({ action: "skip", hijri_only: true })] }),
    row(5, { branch_action: "unchanged", licenses: [license({ warnings: ["التاريخ الهجري لا يطابق"] })] }),
  ];

  it("filters by refusal, branch action, Hijri-only and warnings", () => {
    const keys = (filter: Parameters<typeof matchesMasterFilter>[1]) => rows.filter((r) => matchesMasterFilter(r, filter)).map((r) => r.row);
    expect([keys("all"), keys("invalid"), keys("create"), keys("update"), keys("unchanged"), keys("hijri"), keys("warnings")])
      .toEqual([[2, 3, 4, 5], [3], [2], [4], [5], [4], [5]]);
  });

  it("opens on the refused rows, else the Hijri-only ones, else all", () => {
    expect([firstFilter({ counts: counts(1, 2) as never }), firstFilter({ counts: counts(0, 2) as never }), firstFilter({ counts: counts(0, 0) as never })])
      .toEqual(["invalid", "hijri", "all"]);
  });

  it("pages of twenty; a page past the end shows the last one", () => {
    const many = Array.from({ length: MASTER_PAGE_SIZE + 3 }, (_, i) => row(i + 2));
    expect([pageOfMasterRows(many, "all", 2).rows.length, pageOfMasterRows(many, "all", 9).page]).toEqual([3, 2]);
  });
});

describe("preview and commit", () => {
  it("a file that is not .xlsx is not sent; a good one goes to POST /imports/master as a form", async () => {
    await expect(previewMaster(new File(["x"], "sheet.csv"))).rejects.toMatchObject({ status: 422 });
    api.apiFetch.mockResolvedValue({ data: {}, total: null });
    await previewMaster(new File(["x"], "sheet.xlsx"));
    await commitMaster(12);
    expect(api.apiFetch.mock.calls.map(([path, init]) => [path, init.method, init.body instanceof FormData])).toEqual([
      ["/imports/master", "POST", true], ["/imports/master/12/commit", "POST", false],
    ]);
  });

  it("409 import_changed asks for a new preview; 410 import_expired too; anything else keeps the preview", () => {
    expect(importFailure(new ApiError(409, "x", null, "import_changed"))).toBe("changed");
    expect(importFailure(new ApiError(410, "x", null, "import_expired"))).toBe("expired");
    expect(importFailure(new ApiError(409, "x", null, "other"))).toBe("other");
  });
});
