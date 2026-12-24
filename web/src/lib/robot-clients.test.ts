import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { canOpenPage } from "./page-permissions";
import {
  CLIENT_ACTIONS,
  clientStatus,
  createRobotClient,
  DEFAULT_DAYS,
  EMPTY_FORM,
  listRobotClients,
  MAX_DAYS,
  mergeClient,
  revokeRobotClient,
  rotateRobotClient,
  splitIssued,
  toggleAction,
  tokenReducer,
  validateClientForm,
  validDays,
  type ClientForm,
  type IssuedToken,
} from "./robot-clients";
import { visibleNavItems } from "@/components/layout/nav";
import ar from "@/i18n/ar.json";
import { translate } from "@/i18n/provider";
import * as gen from "@/schemas/generated/zod.gen";
import type { RobotClientIssued, RobotClientOut } from "@/types";

vi.mock("./oidc", () => ({ getAccessToken: async () => "user-session", renewSilently: async () => null, getUserManager: () => null }));

/** An invented placeholder, never a real token. */
const FAKE_TOKEN = "bwr_PLACEHOLDER_not_a_real_token_0000000000";
const client: RobotClientOut = {
  key: "masar_batch", display_name_ar: "روبوت مسار اليومي", actions: ["masar_open_request"], is_active: true,
  expires_at: "2027-03-21T09:00:00+03:00", created_at: "2026-12-21T09:00:00+03:00",
  rotated_at: null, revoked_at: null, last_used_at: null,
};
const issued: RobotClientIssued = { ...client, token: FAKE_TOKEN };
const valid: ClientForm = { key: "masar_batch", display_name_ar: "روبوت مسار اليومي", actions: ["masar_open_request"], days: "90" };

const fetchMock = vi.fn<typeof fetch>();
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("the «إضافة توكن روبوت» form", () => {
  it("starts empty with 90 days and builds the body the contract accepts", () => {
    expect(EMPTY_FORM.days).toBe(String(DEFAULT_DAYS));
    expect(DEFAULT_DAYS).toBe(90);
    const { errors, body } = validateClientForm({ ...valid, key: " masar_batch ", display_name_ar: " روبوت مسار اليومي " });
    expect(errors).toEqual({});
    expect(body).toEqual({ key: "masar_batch", display_name_ar: "روبوت مسار اليومي", actions: ["masar_open_request"], days: 90 });
    expect(gen.zCreateRobotClientAdminRobotClientsPostBody.safeParse(body).success).toBe(true);
  });

  it("says what is missing in Arabic and builds no body", () => {
    const { errors, body } = validateClientForm({ key: "", display_name_ar: "  ", actions: [], days: "" });
    expect(body).toBeNull();
    expect(errors).toEqual({
      key: "robotClients.errors.keyRequired",
      display_name_ar: "robotClients.errors.nameRequired",
      actions: "robotClients.errors.actionsRequired",
      days: "robotClients.errors.daysRequired",
    });
  });

  it.each([
    ["one letter", "m", "keyLength"],
    ["too long", `m${"a".repeat(64)}`, "keyLength"],
    ["capital letters", "Masar_batch", "keyPattern"],
    ["a leading digit", "1masar", "keyPattern"],
    ["a hyphen", "masar-batch", "keyPattern"],
    ["a space", "masar batch", "keyPattern"],
    ["Arabic letters", "مسار", "keyPattern"],
  ])("refuses a key with %s", (_name, key, error) => {
    expect(validateClientForm({ ...valid, key }).errors.key).toBe(`robotClients.errors.${error}`);
  });

  it("refuses a name over 200 characters", () => {
    expect(validateClientForm({ ...valid, display_name_ar: "ا".repeat(201) }).errors.display_name_ar).toBe("robotClients.errors.nameLength");
  });

  it("keeps only the API's actions, once each", () => {
    expect(validateClientForm({ ...valid, actions: ["pay_fees"] }).errors.actions).toBe("robotClients.errors.actionsRequired");
    expect(validateClientForm({ ...valid, actions: ["masar_read_reply", "pay_fees", "masar_read_reply"] }).body?.actions).toEqual(["masar_read_reply"]);
    expect(toggleAction(["masar_open_request"], "masar_read_reply", true)).toEqual(["masar_open_request", "masar_read_reply"]);
    expect(toggleAction(["masar_open_request", "masar_read_reply"], "masar_open_request", false)).toEqual(["masar_read_reply"]);
  });

  it.each([
    ["0", "daysRange"],
    ["366", "daysRange"],
    ["1.5", "daysWhole"],
    ["-3", "daysWhole"],
    ["abc", "daysWhole"],
  ])("refuses %s days", (days, error) => {
    expect(validDays(days)).toEqual({ error: `robotClients.errors.${error}` });
  });

  it("allows 1 to the API's maximum, which the contract also allows", () => {
    expect(validDays("1")).toEqual({ days: 1 });
    expect(validDays(String(MAX_DAYS))).toEqual({ days: MAX_DAYS });
    expect(gen.zRobotClientCreate.safeParse({ ...validateClientForm(valid).body, days: MAX_DAYS }).success).toBe(true);
    expect(gen.zRobotClientCreate.safeParse({ ...validateClientForm(valid).body, days: MAX_DAYS + 1 }).success).toBe(false);
    expect(gen.zRobotClientRotate.safeParse({ days: MAX_DAYS + 1 }).success).toBe(false);
  });

  it("offers the contract's actions, the two Masar ones among them, each with an Arabic label", () => {
    expect(CLIENT_ACTIONS).toEqual(expect.arrayContaining(["masar_open_request", "masar_read_reply"]));
    for (const action of CLIENT_ACTIONS) {
      const label = translate(`robotClients.actions.${action}`);
      expect(label).not.toBe(`robotClients.actions.${action}`);
      expect(label).toMatch(/[ء-ي]/);
    }
  });

  it("has an Arabic message for every error key", () => {
    const keys = Object.keys(ar.robotClients.errors);
    expect(keys.length).toBeGreaterThan(0);
    for (const key of keys) expect(translate(`robotClients.errors.${key}`)).toMatch(/[ء-ي]/);
  });
});

describe("a client's status", () => {
  const now = Date.parse("2026-12-21T12:00:00+03:00");
  it("is «ملغي» once revoked, «منتهي» past its expiry, otherwise «نشط»", () => {
    expect(clientStatus(client, now)).toBe("active");
    expect(clientStatus({ ...client, expires_at: "2026-12-20T12:00:00+03:00" }, now)).toBe("expired");
    expect(clientStatus({ ...client, revoked_at: "2026-12-21T10:00:00+03:00", expires_at: "2026-12-20T12:00:00+03:00" }, now)).toBe("revoked");
    expect([ar.robotClients.status.active, ar.robotClients.status.revoked, ar.robotClients.status.expired]).toEqual(["نشط", "ملغي", "منتهي"]);
  });
});

describe("the token is shown once and kept nowhere else", () => {
  const shown: IssuedToken = { key: "masar_batch", token: FAKE_TOKEN, kind: "created" };

  it("closing the dialog forgets the token", () => {
    const open = tokenReducer([], { type: "show", issued: shown });
    expect(open[0]?.token).toBe(FAKE_TOKEN);
    expect(tokenReducer(open, { type: "close" })).toEqual([]);
  });

  it("a second token waits for the first dialog instead of replacing it", () => {
    const rotated: IssuedToken = { key: "masar_reader", token: `${FAKE_TOKEN}_2`, kind: "rotated" };
    const both = tokenReducer(tokenReducer([], { type: "show", issued: shown }), { type: "show", issued: rotated });
    expect(both.map((t) => t.key)).toEqual(["masar_batch", "masar_reader"]);
    const next = tokenReducer(both, { type: "close" });
    expect(next).toEqual([rotated]);
    expect(tokenReducer(next, { type: "close" })).toEqual([]);
  });

  it("an action value newer than this build does not lose the issued token", () => {
    const newer = { ...issued, actions: ["masar_future_action"] } as unknown as RobotClientIssued;
    const { client: row, token } = splitIssued(newer, "rotated");
    expect(token.token).toBe(FAKE_TOKEN);
    expect(row.actions).toEqual(["masar_future_action"]);
    expect(JSON.stringify(row)).not.toContain(FAKE_TOKEN);
  });

  it("the list row of an issued answer carries no token", () => {
    const { client: row, token } = splitIssued(issued, "rotated");
    expect(token).toEqual({ key: "masar_batch", token: FAKE_TOKEN, kind: "rotated" });
    expect(row).toEqual(client);
    expect(JSON.stringify(mergeClient([client], row))).not.toContain(FAKE_TOKEN);
  });

  it("the list drops a token even if the API ever sent one", async () => {
    fetchMock.mockResolvedValueOnce(json([issued]));
    const rows = await listRobotClients();
    expect(JSON.stringify(rows)).not.toContain(FAKE_TOKEN);
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/admin\/robot-clients$/);
  });

  it("create and rotate never log, store or cache the token", async () => {
    const spies = ["log", "info", "warn", "error", "debug"].map((name) => vi.spyOn(console, name as "log"));
    const storage = { setItem: vi.fn(), getItem: vi.fn(), removeItem: vi.fn(), clear: vi.fn(), key: vi.fn(), length: 0 };
    vi.stubGlobal("localStorage", storage);
    vi.stubGlobal("sessionStorage", storage);
    fetchMock.mockResolvedValueOnce(json(issued, 201)).mockResolvedValueOnce(json({ ...issued, rotated_at: client.created_at }));

    const body = validateClientForm(valid).body;
    expect(body).not.toBeNull();
    expect((await createRobotClient(body!)).token).toBe(FAKE_TOKEN);
    expect((await rotateRobotClient("masar_batch", 30)).token).toBe(FAKE_TOKEN);

    for (const spy of spies) expect(spy).not.toHaveBeenCalled();
    expect(storage.setItem).not.toHaveBeenCalled();
    const [createUrl, createInit] = fetchMock.mock.calls[0];
    const [rotateUrl, rotateInit] = fetchMock.mock.calls[1];
    expect(String(createUrl)).toMatch(/\/admin\/robot-clients$/);
    expect([createInit?.method, JSON.parse(String(createInit?.body))]).toEqual(["POST", body]);
    expect(String(rotateUrl)).toMatch(/\/admin\/robot-clients\/masar_batch\/rotate$/);
    expect(JSON.parse(String(rotateInit?.body))).toEqual({ days: 30 });
    // Nothing about the token reaches a URL.
    expect(fetchMock.mock.calls.map(([url]) => String(url)).join(" ")).not.toContain(FAKE_TOKEN);
  });

  it("revoke posts to the client's own route", async () => {
    fetchMock.mockResolvedValueOnce(json({ ...client, is_active: false, revoked_at: client.created_at }));
    expect((await revokeRobotClient("masar_batch")).revoked_at).not.toBeNull();
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/admin\/robot-clients\/masar_batch\/revoke$/);
    expect(fetchMock.mock.calls[0][1]?.method).toBe("POST");
  });

  /** Every source file of the screen: the page, its hook, its components and this module. */
  function screenFiles(): string[] {
    const src = fileURLToPath(new URL("..", import.meta.url));
    const dirs = [join(src, "app/admin/robot-clients"), join(src, "components/robot-clients")];
    const files = dirs.flatMap((dir) => readdirSync(dir).map((name) => join(dir, name)).filter((path) => statSync(path).isFile()));
    return [...files, join(src, "lib/robot-clients.ts")];
  }

  it("the screen has no query cache, storage, logging or URL for it", () => {
    const forbidden = /\b(useQuery|useMutation|useQueryClient|useCustom|useCustomMutation|useList|useOne|useCreate|useUpdate|useInvalidate)\b|@tanstack|localStorage|sessionStorage|indexedDB|document\.cookie|console\.|router\.(push|replace)|useSearchParams|history\.(push|replace)State|sendBeacon/;
    const files = screenFiles();
    expect(files.length).toBeGreaterThanOrEqual(7);
    for (const path of files) expect([path, forbidden.test(readFileSync(path, "utf8"))]).toEqual([path, false]);
  });
});

describe("who sees the page", () => {
  const manager = ["assets:read", "assets:update", "cases:read", "tasks:read", "imports:create", "robots:diagnose"];
  it.each([
    ["the admin's wildcard", ["*:*"], true],
    ["the permission itself", ["robots:manage"], true],
    ["robots:* ", ["robots:*"], true],
    ["a licensing manager", manager, false],
    ["case_triggers:manage alone", ["case_triggers:manage"], false],
    ["nobody", [], false],
  ])("%s", (_name, permissions, allowed) => {
    expect(canOpenPage(permissions, "/admin/robot-clients")).toBe(allowed);
    const item = visibleNavItems(permissions).find((nav) => nav.href === "/admin/robot-clients");
    expect(Boolean(item)).toBe(allowed);
    if (item) expect(item.more).toBe(true);
  });
});
