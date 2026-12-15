import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./oidc", () => ({ getAccessToken: async () => "token", renewSilently: async () => null, getUserManager: () => null }));

import { ApiError, apiDownload, CONTRACT_MESSAGE, INVALID_INPUT_MESSAGE } from "./api";
import {
  commitImport, downloadTemplate, IMPORT_PAGE_SIZE, importFailure, importFileIssue, matchesRowFilter, pageOfRows, previewImport,
} from "./license-import";
import type { ImportRow } from "@/types";

const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();
const MB = 1024 * 1024;
const sheet = (name = "licenses.xlsx", size = 1000): File => ({ name, size, type: "" }) as File;
const counts = { rows: 2, valid: 1, invalid: 1, new_licenses: 1, superseded: 0, unchanged: 0, new_branches: 0 };
const row = (n: number, change: Partial<ImportRow> = {}): ImportRow => ({
  row: n, branch_code: "RYD-001", branch_name: "فرع تجريبي", kind: "balady", number: `TEST-${n}`, expiry_date: "2027-01-01",
  valid: true, action: "new_license", new_branch: false, reasons: [], ...change,
});
const preview = {
  import_id: 5, filename: "licenses.xlsx", created_at: "2026-12-14T08:00:00", expires_at: "2026-12-15T08:00:00", counts,
  rows: [row(2), row(3, { valid: false, action: null, reasons: ["تاريخ الانتهاء مطلوب"] })],
};
const json = (body: unknown, status = 200): Response => new Response(JSON.stringify(body), { status });

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  fetchMock.mockReset();
});

describe("import file", () => {
  it.each([
    ["an .xlsx of 5 MB", sheet("a.XLSX", 5 * MB), null],
    ["a file over 5 MB", sheet("a.xlsx", 5 * MB + 1), "licenseImport.fileSize"],
    ["an empty file", sheet("a.xlsx", 0), "licenseImport.fileEmpty"],
    ["a macro workbook", sheet("a.xlsm"), "licenseImport.fileType"],
    ["a CSV", sheet("a.csv"), "licenseImport.fileType"],
    ["a name that only contains .xlsx", sheet("a.xlsx.exe"), "licenseImport.fileType"],
  ])("%s", (_name, file, key) => {
    expect(importFileIssue(file)?.key ?? null).toBe(key);
  });

  it("an invalid file is not uploaded", async () => {
    await expect(previewImport(sheet("a.csv"))).rejects.toMatchObject({ status: 422, message: INVALID_INPUT_MESSAGE });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("preview and commit", () => {
  it("uploads the sheet and returns the checked preview", async () => {
    fetchMock.mockResolvedValue(json(preview, 201));
    const found = await previewImport(new File(["x"], "licenses.xlsx"));
    expect(found.rows).toHaveLength(2);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url.endsWith("/api/v1/imports/licenses")).toBe(true);
    expect(init.body).toBeInstanceOf(FormData);
  });

  it("a preview that does not match the contract is an error, not a table", async () => {
    fetchMock.mockResolvedValue(json({ ...preview, rows: [{ row: 2 }] }, 201));
    await expect(previewImport(new File(["x"], "licenses.xlsx"))).rejects.toMatchObject({ message: CONTRACT_MESSAGE });
  });

  it("a repeated commit answers 200 with the saved result", async () => {
    fetchMock.mockResolvedValue(json({ import_id: 5, counts }, 200));
    expect((await commitImport(5)).counts.valid).toBe(1);
  });

  it("commit posts to the import and returns its counts", async () => {
    fetchMock.mockResolvedValue(json({ import_id: 5, counts }));
    expect((await commitImport(5)).counts.valid).toBe(1);
    expect(fetchMock.mock.calls[0][0].endsWith("/api/v1/imports/5/commit")).toBe(true);
  });

  it.each([
    [409, "import_changed", "changed"],
    [410, "import_expired", "expired"],
    [409, "case_robot_busy", "other"],
    [409, null, "other"],
    [410, null, "other"],
    [403, null, "other"],
    [500, null, "other"],
  ])("a commit answered %i with code %s means %s", async (status, code, expected) => {
    fetchMock.mockResolvedValue(json({ detail: "رسالة تجريبية", ...(code ? { code } : {}) }, status));
    const error: unknown = await commitImport(5).catch((cause: unknown) => cause);
    expect(error).toBeInstanceOf(ApiError);
    expect(importFailure(error)).toBe(expected);
  });
});

describe("the template", () => {
  it("is downloaded with the user's token as a file", async () => {
    fetchMock.mockResolvedValue(new Response(new Blob(["PK"]), { status: 200 }));
    const blob = await downloadTemplate();
    expect(blob.size).toBe(2);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url.endsWith("/api/v1/imports/licenses/template")).toBe(true);
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer token");
  });

  it("a refusal carries the API's Arabic message", async () => {
    fetchMock.mockResolvedValue(json({ detail: "غير مسموح لك بهذا الإجراء" }, 403));
    await expect(downloadTemplate()).rejects.toMatchObject({ status: 403, message: "غير مسموح لك بهذا الإجراء" });
  });

  it("apiDownload refuses a route that is not a listed file route, before sending", async () => {
    await expect(apiDownload("/cases")).rejects.toMatchObject({ status: 422 });
    await expect(apiDownload("/not-a-route")).rejects.toMatchObject({ status: 422 });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("row filters and paging", () => {
  const rows = [
    row(2), row(3, { action: "supersede" }), row(4, { action: "unchanged" }), row(5, { new_branch: true }),
    row(6, { valid: false, action: null, reasons: ["x"] }), row(7, { valid: false, action: "supersede", reasons: ["y"] }),
  ];

  it.each([
    ["all", [2, 3, 4, 5, 6, 7]],
    ["valid", [2, 3, 4, 5]],
    ["invalid", [6, 7]],
    ["new_license", [2, 5]],
    ["supersede", [3]],
    ["unchanged", [4]],
    ["new_branch", [5]],
  ] as const)("%s", (filter, expected) => {
    expect(rows.filter((item) => matchesRowFilter(item, filter)).map((item) => item.row)).toEqual(expected);
  });

  it("pages the filtered rows and clamps the page", () => {
    const many = Array.from({ length: IMPORT_PAGE_SIZE * 2 + 3 }, (_, index) => row(index + 2));
    expect(pageOfRows(many, "all", 1).rows).toHaveLength(IMPORT_PAGE_SIZE);
    expect(pageOfRows(many, "all", 3)).toMatchObject({ page: 3, pages: 3, total: many.length });
    expect(pageOfRows(many, "all", 3).rows).toHaveLength(3);
    expect(pageOfRows(many, "all", 99).page).toBe(3);
    expect(pageOfRows(many, "invalid", 1)).toMatchObject({ page: 1, pages: 1, total: 0 });
  });
});
