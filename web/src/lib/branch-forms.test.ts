import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ apiFetch: vi.fn() }));
vi.mock("./api", async (original) => ({ ...(await original<typeof import("./api")>()), apiFetch: api.apiFetch }));

import { ApiError } from "./api";
import { createBody, deactivateBranch, EMPTY_BRANCH_FORM, formOf, patchBody, saveBranch } from "./branch-forms";
import type { BranchDetail } from "@/types";

const branch: BranchDetail = { id: 4, code: "RYD-001", name: "فرع العليا", city: "الرياض", municipality: null, region_id: 2, is_active: true, attributes: null };
const sent = () => api.apiFetch.mock.calls.map(([path, init]) => [path, init?.method, JSON.parse(init?.body ?? "null")]);

beforeEach(() => vi.resetAllMocks());

describe("create", () => {
  it("trims, sends empty optional fields as null and the region as a number", () => {
    const checked = createBody({ code: " A#B ", name: " فرع ", city: " ", municipality: "", region: "3" });
    expect(checked).toEqual({ ok: true, body: { code: "A#B", name: "فرع", city: null, municipality: null, region_id: 3 } });
    expect(createBody({ ...EMPTY_BRANCH_FORM, code: "X", name: "فرع" })).toMatchObject({ ok: true, body: { region_id: null } });
  });

  it("refuses an empty code, a blank name and over-long fields before sending", () => {
    expect(createBody({ ...EMPTY_BRANCH_FORM, name: "   " })).toEqual({ ok: false, fields: ["code", "name"] });
    expect(createBody({ ...EMPTY_BRANCH_FORM, code: "x".repeat(65), name: "ن", city: "c".repeat(201) })).toEqual({ ok: false, fields: ["city", "code"] });
  });
});

describe("edit", () => {
  it("sends only what changed, never the code; a cleared region is null", () => {
    const form = { ...formOf(branch), code: "CHANGED", city: "جدة", region: "" };
    expect(patchBody(branch, form)).toEqual({ ok: true, body: { city: "جدة", region_id: null } });
  });

  it("nothing changed: nothing to send; a blank name is refused", () => {
    expect(patchBody(branch, formOf(branch))).toBeNull();
    expect(patchBody(branch, { ...formOf(branch), name: "  " })).toEqual({ ok: false, fields: ["name"] });
  });
});

describe("saving", () => {
  it("POST for a new branch, PATCH for an edit, nothing when unchanged or invalid", async () => {
    api.apiFetch.mockResolvedValue({ data: branch, total: null });
    await saveBranch(undefined, { ...EMPTY_BRANCH_FORM, code: "N-1", name: "جديد" });
    await saveBranch(branch, { ...formOf(branch), name: "اسم آخر" });
    expect(await saveBranch(branch, formOf(branch))).toEqual({ ok: true, branch });
    expect(await saveBranch(undefined, EMPTY_BRANCH_FORM)).toEqual({ ok: false, fields: ["code", "name"] });
    expect(sent()).toEqual([
      ["/branches", "POST", { code: "N-1", name: "جديد", city: null, municipality: null, region_id: null }],
      ["/branches/4", "PATCH", { name: "اسم آخر" }],
    ]);
  });

  it("deactivating is a PATCH of is_active=false, never a delete", async () => {
    api.apiFetch.mockResolvedValue({ data: { ...branch, is_active: false }, total: null });
    await deactivateBranch(4);
    expect(sent()).toEqual([["/branches/4", "PATCH", { is_active: false }]]);
  });

  it("the server's refusal reaches the form with its own message (409 branch_code_taken)", async () => {
    api.apiFetch.mockRejectedValue(new ApiError(409, "رمز الفرع مستخدم من قبل", null, "branch_code_taken"));
    await expect(saveBranch(undefined, { ...EMPTY_BRANCH_FORM, code: "RYD-001", name: "فرع" })).rejects.toMatchObject({ status: 409, message: "رمز الفرع مستخدم من قبل" });
  });
});
