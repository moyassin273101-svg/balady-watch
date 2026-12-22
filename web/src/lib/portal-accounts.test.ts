import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { accountOptions, accountsView, canSaveWithAccounts, listPortalAccounts, portalLabel } from "./portal-accounts";
import { translate } from "@/i18n/provider";
import type { PortalAccountItem } from "@/types";

vi.mock("./oidc", () => ({ getAccessToken: async () => "user-session", renewSilently: async () => null, getUserManager: () => null }));

const ACCOUNTS: PortalAccountItem[] = [
  { key: "balady_main", portal: "balady", display_name_ar: "حساب بلدي الرئيسي" },
  { key: "masar_main", portal: "masar", display_name_ar: "حساب مسار" },
];
const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("accountsView: the select's states", () => {
  it("is loading while the list is on its way", () => {
    expect(accountsView({ loading: true, error: null, data: null })).toBe("loading");
  });

  it("is error when the list failed", () => {
    expect(accountsView({ loading: false, error: new Error("403"), data: null })).toBe("error");
  });

  it("is empty when the tenant has no account yet", () => {
    expect(accountsView({ loading: false, error: null, data: [] })).toBe("empty");
  });

  it("is ready with at least one account", () => {
    expect(accountsView({ loading: false, error: null, data: ACCOUNTS })).toBe("ready");
  });
});

describe("canSaveWithAccounts: a new robot needs an account it can pick", () => {
  it.each([
    ["loading", false],
    ["error", false],
    ["empty", false],
    ["ready", true],
  ] as const)("new robot, %s -> %s", (view, expected) => {
    expect(canSaveWithAccounts(view, false)).toBe(expected);
  });

  it("never blocks an edit (the account is read-only there)", () => {
    expect(canSaveWithAccounts("empty", true)).toBe(true);
    expect(canSaveWithAccounts("error", true)).toBe(true);
  });
});

describe("accountOptions", () => {
  it("keeps the API's order", () => {
    expect(accountOptions(ACCOUNTS, "").map((a) => a.key)).toEqual(["balady_main", "masar_main"]);
    expect(accountOptions(ACCOUNTS, "masar_main")).toEqual(ACCOUNTS);
  });

  it("keeps an edited robot's account that the list no longer has, by its key", () => {
    expect(accountOptions(ACCOUNTS, "old_account")[0]).toEqual({ key: "old_account", portal: "", display_name_ar: "old_account" });
  });
});

describe("portalLabel", () => {
  it("names the known portals in Arabic and falls back to the key", () => {
    expect(portalLabel("balady", translate)).toBe("بلدي");
    expect(portalLabel("masar", translate)).toBe("مسار");
    expect(portalLabel("civil_defense", translate)).toBe("civil_defense");
    expect(portalLabel("", translate)).toBe("");
  });
});

describe("listPortalAccounts", () => {
  it("reads GET /admin/portal-accounts", async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify(ACCOUNTS), { status: 200, headers: { "Content-Type": "application/json" } }));
    const accounts = await listPortalAccounts();
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/api\/v1\/admin\/portal-accounts$/);
    expect(accounts.map((a) => a.key)).toEqual(["balady_main", "masar_main"]);
  });

  it("rejects when the API refuses, so the select shows its error state", async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ detail: "غير مسموح" }), { status: 403, headers: { "Content-Type": "application/json" } }));
    await expect(listPortalAccounts()).rejects.toThrow("غير مسموح");
  });
});
