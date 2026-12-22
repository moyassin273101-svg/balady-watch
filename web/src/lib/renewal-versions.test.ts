import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { canOpenPage } from "./page-permissions";
import { listRenewalVersions, setRenewalVersion, versionChoices, versionRefusal } from "./renewal-versions";
import ar from "@/i18n/ar.json";
import type { RenewalVersionOut } from "@/types";

vi.mock("./oidc", () => ({ getAccessToken: async () => "user-session", renewSilently: async () => null, getUserManager: () => null }));

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const ROW: RenewalVersionOut = { template_kind: "balady_renewal", version: 3, versions: [3, 4], default: 3, updated_at: null };

describe("versionChoices", () => {
  it("lists the versions newest first, marking the current one and the default", () => {
    expect(versionChoices(ROW)).toEqual([
      { version: 4, current: false, isDefault: false },
      { version: 3, current: true, isDefault: true },
    ]);
    expect(versionChoices({ ...ROW, version: 4 })[0]).toEqual({ version: 4, current: true, isDefault: false });
  });
});

describe("the renewal versions API", () => {
  it("reads the list", async () => {
    fetchMock.mockResolvedValue(json([ROW]));
    expect(await listRenewalVersions()).toEqual([ROW]);
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/api\/v1\/admin\/renewal-versions$/);
  });

  it("sends PUT {version} to the kind's route", async () => {
    fetchMock.mockResolvedValue(json({ ...ROW, version: 4, updated_at: "2026-12-22T10:00:00Z" }));
    expect((await setRenewalVersion("balady_renewal", 4)).version).toBe(4);
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v1\/admin\/renewal-versions\/balady_renewal$/);
    expect(init?.method).toBe("PUT");
    expect(JSON.parse(String(init?.body))).toEqual({ version: 4 });
  });

  it("refuses a version outside the schema before sending", async () => {
    await expect(setRenewalVersion("balady_renewal", 0)).rejects.toThrow();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("shows the 409 detail as sent, with the link to the robots page", async () => {
    const detail = "لا يمكن تفعيل الإصدار 4 قبل إعداد: حساب «مسار» (masar_main)؛ روبوت نشط (batch) لخطوة «فتح طلب إفادة الإخلاء في مسار» على الحساب masar_main";
    fetchMock.mockResolvedValue(json({ detail }, 409));
    const cause = await setRenewalVersion("balady_renewal", 4).catch((e: unknown) => e);
    expect(versionRefusal(cause, "generic")).toEqual({ message: detail, setup: true });
  });

  it.each([
    [403, "غير مسموح"],
    [404, "نوع غير معروف"],
    [422, "إصدار غير معروف"],
  ])("shows the API's detail on %i, without the robots link", async (status, detail) => {
    fetchMock.mockResolvedValue(json({ detail }, status));
    const cause = await setRenewalVersion("balady_renewal", 4).catch((e: unknown) => e);
    expect(versionRefusal(cause, "generic")).toEqual({ message: detail, setup: false });
  });

  it("falls back to the generic message otherwise", () => {
    expect(versionRefusal(new TypeError("Failed to fetch"), "generic")).toEqual({ message: "generic", setup: false });
  });
});

describe("admin only", () => {
  it("opens the page with case_settings:manage (the admin's *:*) and for no other role", () => {
    expect(canOpenPage(["*:*"], "/admin/renewal-versions")).toBe(true);
    expect(canOpenPage(["case_settings:manage"], "/admin/renewal-versions")).toBe(true);
    expect(canOpenPage(["masar_replies:record", "closure_decisions:decide", "tasks:read"], "/admin/renewal-versions")).toBe(false);
    expect(canOpenPage(["users:manage"], "/admin/renewal-versions")).toBe(false);
  });

  it("says in the confirmation that open cases keep their version", () => {
    expect(ar.renewalVersions.confirmBody).toBe("الحالات المفتوحة تبقى على إصدارها؛ الإصدار الجديد للحالات الجديدة فقط.");
  });
});
