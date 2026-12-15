import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiFetch, INVALID_INPUT_MESSAGE } from "./api";
import { assetHref, assetStatusClass, isBlockedStatus } from "./asset-status";
import {
  certificateIssue, confirmDraft, extractLicense, freshDownloadUrl, hasVersions, isDownloadUrl, listAssetDocuments, listAssetVersions,
  isCaseDecisionRequired, isDraftExpired, needsCaseDecision, reviewFieldsOf, reviewIssues, savedResultOf, setAssetStatus, statusIssue,
} from "./license-intake";
import { canOpenPage } from "./page-permissions";
import ar from "@/i18n/ar.json";
import type { LicenseDraftOut, SupersedePreview } from "@/types";

vi.mock("./api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api")>();
  return { ...actual, apiFetch: vi.fn() };
});
vi.mock("./oidc", () => ({ getAccessToken: async () => "token", renewSilently: async () => null, getUserManager: () => null }));
const fetchMock = vi.mocked(apiFetch);

beforeEach(() => {
  fetchMock.mockReset();
});

const MB = 1024 * 1024;
const pdf = (size = 1000): File => ({ name: "cert.pdf", type: "application/pdf", size }) as File;
const old: SupersedePreview = { asset_id: 4, kind: "balady", number: "TEST-OLD-1", expiry_date: "2027-03-01", status: "active", open_case_id: 9, case_rule: "ask" };
const draft: LicenseDraftOut = {
  draft_id: 7, branch_code: "RYD-001", filename: "cert.pdf", content_type: "application/pdf", size: 1000,
  created_at: "2026-12-14T08:00:00", expires_at: "2026-12-15T08:00:00", supersedes: old,
  extracted: { kind: "balady", number: "TEST-NEW-1", issue_date: null, expiry_date: "2027-02-01", uncertain_fields: ["expiry_date"] },
};
const fields = { kind: "balady", number: " TEST-NEW-1 ", issue_date: "", expiry_date: "2028-01-01" };

describe("refusal codes and saved results", () => {
  it("branches on the API's code, not on the status or the sentence", () => {
    expect(isCaseDecisionRequired(new ApiError(409, "أي جملة", null, "case_decision_required"))).toBe(true);
    expect(isCaseDecisionRequired(new ApiError(409, "أي جملة", null, "case_robot_busy"))).toBe(false);
    expect(isCaseDecisionRequired(new ApiError(409, "أي جملة"))).toBe(false);
    expect(isDraftExpired(new ApiError(410, "x", null, "draft_expired"))).toBe(true);
    expect(isDraftExpired(new ApiError(410, "x"))).toBe(false);
    expect(isDraftExpired(new Error("x"))).toBe(false);
  });

  it("a confirmed draft shows its saved result; an open one shows none", () => {
    const result = { license: { id: 1 }, superseded_id: null, dependency_warnings: [] } as never;
    expect(savedResultOf({ ...draft, confirmed_at: "2026-12-15T08:00:00", result })).toBe(result);
    expect(savedResultOf(draft)).toBeNull();
    expect(savedResultOf(null)).toBeNull();
  });

  it("a repeated confirm answering 200 returns the saved result", async () => {
    const saved = { license: { id: 9 } } as never;
    fetchMock.mockResolvedValueOnce({ data: saved, total: null } as never);
    expect(await confirmDraft(7, fields, null)).toBe(saved);
  });
});

describe("certificate file", () => {
  it.each([
    ["a PDF of 20 MB", pdf(20 * MB), null],
    ["a file over 20 MB", pdf(20 * MB + 1), "intake.fileSize"],
    ["an empty file", pdf(0), "intake.fileEmpty"],
    ["a Word file", { type: "application/msword", size: 10 }, "intake.fileType"],
    ["a file with no type", { type: "", size: 10 }, "intake.fileType"],
  ])("%s", (_name, file, key) => {
    expect(certificateIssue(file)?.key ?? null).toBe(key);
  });
});

describe("extractLicense", () => {
  it("sends the branch, the chosen kind and the file as form data", async () => {
    fetchMock.mockResolvedValue({ data: draft, total: null });
    await extractLicense(" RYD-001 ", "balady", pdf());
    const [path, init] = fetchMock.mock.calls[0];
    const body = init?.body as FormData;
    expect([path, init?.method]).toEqual(["/licenses/extract", "POST"]);
    expect([body.get("branch_code"), body.get("kind")]).toEqual(["RYD-001", "balady"]);
    expect(body.get("file")).toBeTruthy();
  });

  it("leaves the kind out when the model decides", async () => {
    fetchMock.mockResolvedValue({ data: draft, total: null });
    await extractLicense("RYD-001", null, pdf());
    expect((fetchMock.mock.calls[0][1]?.body as FormData).has("kind")).toBe(false);
  });

  it.each([
    ["no branch", "", pdf()],
    ["a branch code over 64 characters", "B".repeat(65), pdf()],
    ["a file that is too large", "RYD-001", pdf(20 * MB + 1)],
  ])("sends nothing with %s", async (_name, branch, file) => {
    await expect(extractLicense(branch, null, file)).rejects.toMatchObject({ status: 422, message: INVALID_INPUT_MESSAGE });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("review fields", () => {
  it("starts from what was read, empty text for what was not", () => {
    expect(reviewFieldsOf(draft)).toEqual({ kind: "balady", number: "TEST-NEW-1", issue_date: "", expiry_date: "2027-02-01" });
  });

  it("accepts valid fields", () => {
    expect(reviewIssues(fields)).toEqual({});
    expect(reviewIssues({ ...fields, issue_date: "2027-01-01", number: "" })).toEqual({});
  });

  it.each([
    ["no expiry date", { expiry_date: "" }, "expiry_date", "intake.expiryRequired"],
    ["a year before 2000 (an unconverted Hijri date)", { expiry_date: "1448-05-01" }, "expiry_date", "intake.dateRange"],
    ["a year after 2100", { expiry_date: "2101-01-01" }, "expiry_date", "intake.dateRange"],
    ["a date that does not exist", { expiry_date: "2027-02-30" }, "expiry_date", "intake.dateInvalid"],
    ["issue after expiry", { issue_date: "2028-06-01" }, "issue_date", "intake.issueAfterExpiry"],
    ["an issue year outside the range", { issue_date: "1999-12-31" }, "issue_date", "intake.dateRange"],
    ["a number over 64 characters", { number: "9".repeat(65) }, "number", "intake.numberTooLong"],
    ["no kind", { kind: "" }, "kind", "intake.kindRequired"],
  ])("refuses %s", (_name, change, field, key) => {
    expect(reviewIssues({ ...fields, ...change })[field]?.key).toBe(key);
  });
});

it("an empty expiry gives one message, not a second one about the issue date", () => {
  expect(reviewIssues({ ...fields, issue_date: "2026-01-01", expiry_date: "" })).toEqual({ expiry_date: { key: "intake.expiryRequired" } });
});

describe("needsCaseDecision", () => {
  it.each([
    ["new expiry earlier than the old one", old, "2027-02-01", true],
    ["the same expiry", old, "2027-03-01", true],
    ["a later expiry (the case is closed as renewed)", old, "2027-03-02", false],
    ["no running case", { ...old, open_case_id: null }, "2027-02-01", false],
    ["nothing replaced", null, "2027-02-01", false],
    ["no expiry typed yet", old, "", false],
  ])("%s", (_name, supersedes, expiry, expected) => {
    expect(needsCaseDecision(supersedes, expiry)).toBe(expected);
  });
});

describe("confirmDraft", () => {
  it("sends trimmed fields, null for empty ones, and the case decision", async () => {
    fetchMock.mockResolvedValue({ data: {}, total: null } as never);
    await confirmDraft(7, fields, "transfer");
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/licenses/drafts/7/confirm");
    expect(JSON.parse(String(init?.body))).toEqual({
      kind: "balady", number: "TEST-NEW-1", issue_date: null, expiry_date: "2028-01-01", case_action: "transfer",
    });
  });

  it("sends nothing when a field is invalid", async () => {
    await expect(confirmDraft(7, { ...fields, expiry_date: "" }, null)).rejects.toBeInstanceOf(ApiError);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("status change", () => {
  it.each([
    ["suspend with a reason", "suspended", "قرار تجريبي", null],
    ["suspend without a reason", "suspended", "  ", "assetStatus.reasonRequired"],
    ["cancel without a reason", "cancelled", "", "assetStatus.reasonRequired"],
    ["a reason over 500 characters", "cancelled", "س".repeat(501), "assetStatus.reasonTooLong"],
    ["active again needs no reason", "active", "", null],
    ["active again ignores a long reason typed before", "active", "س".repeat(501), null],
  ] as const)("%s", (_name, status, reason, key) => {
    expect(statusIssue(status, reason)?.key ?? null).toBe(key);
  });

  it("sends the trimmed reason; no reason is sent for active", async () => {
    fetchMock.mockResolvedValue({ data: {}, total: null } as never);
    await setAssetStatus(3, "suspended", " قرار تجريبي ");
    await setAssetStatus(3, "active", "ignored");
    expect(fetchMock.mock.calls.map(([path, init]) => [path, JSON.parse(String(init?.body))])).toEqual([
      ["/assets/3/status", { status: "suspended", reason: "قرار تجريبي" }],
      ["/assets/3/status", { status: "active", reason: null }],
    ]);
  });

  it("sends nothing without the required reason", async () => {
    await expect(setAssetStatus(3, "cancelled", "")).rejects.toMatchObject({ status: 422 });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("documents", () => {
  const doc = {
    id: 11, asset_id: 3, case_id: null, kind: "license_certificate", filename: "cert.pdf", content_type: "application/pdf",
    size: 10, uploaded_at: "2026-12-14T08:00:00", uploaded_by: null, download_url: "https://s3.example.test/k?sig=1", expires_in: 300,
  };

  it("the list kept for display holds no link", async () => {
    fetchMock.mockResolvedValue({ data: [doc], total: null });
    const rows = await listAssetDocuments(3);
    expect(JSON.stringify(rows)).not.toContain("s3.example.test");
    expect(rows[0]).not.toHaveProperty("download_url");
  });

  it("every click asks the API again", async () => {
    fetchMock.mockResolvedValue({ data: [doc], total: null });
    expect(await freshDownloadUrl(3, 11)).toBe(doc.download_url);
    expect(await freshDownloadUrl(3, 11)).toBe(doc.download_url);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("gives no link for a document that is gone or a link that is not http(s)", async () => {
    fetchMock.mockResolvedValue({ data: [{ ...doc, download_url: "javascript:alert(1)" }], total: null });
    expect(await freshDownloadUrl(3, 11)).toBeNull();
    expect(await freshDownloadUrl(3, 99)).toBeNull();
    expect([isDownloadUrl("http://localhost:8333/x"), isDownloadUrl("data:text/html,x"), isDownloadUrl("")]).toEqual([true, false, false]);
  });
});

describe("versions and statuses", () => {
  const item = (id: number, superseded_at: string | null) => ({ id, superseded_at });

  it("asks for archived versions of the branch and kind, current first", async () => {
    fetchMock.mockResolvedValue({ data: [item(1, "2026-01-01T00:00:00"), item(3, null), item(2, "2026-06-01T00:00:00")], total: null } as never);
    const versions = await listAssetVersions("RYD-001", "balady");
    expect(fetchMock.mock.calls[0][0]).toBe("/assets?kind=balady&branch_code=RYD-001&include_archived=true&limit=200&offset=0");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(versions.map((v) => v.id)).toEqual([3, 2, 1]);
  });

  it("reads the next page when a page is full; kinds without versions show no version list", async () => {
    const full = Array.from({ length: 200 }, (_, index) => item(index + 10, "2026-01-01T00:00:00"));
    fetchMock.mockResolvedValueOnce({ data: full, total: null } as never).mockResolvedValueOnce({ data: [item(3, null)], total: null } as never);
    const versions = await listAssetVersions("RYD-001", "balady");
    expect([versions.length, versions[0].id]).toEqual([201, 3]);
    expect(String(fetchMock.mock.calls[1][0])).toContain("offset=200");
    expect([hasVersions("balady"), hasVersions("other")]).toEqual([true, false]);
  });

  it("suspended and cancelled have their own colours and Arabic labels; an unknown status is neutral", () => {
    const classes = ["active", "suspended", "cancelled", "frozen", "constructor"].map(assetStatusClass);
    expect(new Set(classes.slice(0, 3)).size).toBe(3);
    expect(classes[3]).toBe(classes[4]);
    expect([ar.assets.assetStatus.suspended, ar.assets.assetStatus.cancelled]).toEqual(["موقوفة", "ملغاة"]);
    expect([isBlockedStatus("suspended"), isBlockedStatus("cancelled"), isBlockedStatus("active")]).toEqual([true, true, false]);
  });

  it("a license's link carries its branch and kind", () => {
    expect(assetHref({ id: 5, branch_code: "RYD-001", kind: "civil_defense" })).toBe("/assets/5?branch=RYD-001&kind=civil_defense");
  });
});

describe("pages by permission", () => {
  it.each([
    ["branch officer", ["assets:read", "assets:create"], [true, true, false]],
    ["licensing manager", ["assets:read", "assets:create", "assets:update", "imports:create"], [true, true, true]],
    ["a reader", ["assets:read"], [true, false, false]],
    ["admin", ["*:*"], [true, true, true]],
  ])("%s", (_name, permissions, expected) => {
    expect(["/assets/12", "/assets/upload", "/assets/import"].map((path) => canOpenPage(permissions, path))).toEqual(expected);
  });
});
