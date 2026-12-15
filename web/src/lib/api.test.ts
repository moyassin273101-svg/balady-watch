import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const oidc = vi.hoisted(() => ({
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  renewSilently: vi.fn<() => Promise<string | null>>(),
  removeUser: vi.fn<() => Promise<void>>(),
}));

vi.mock("./oidc", () => ({
  getAccessToken: oidc.getAccessToken,
  renewSilently: oidc.renewSilently,
  getUserManager: () => ({ removeUser: oidc.removeUser }),
}));

import { ApiError, apiFetch, buildQuery, errorCode } from "./api";
import { isAuthRoute } from "./oidc-routes";

function reply(status: number, body: unknown = {}, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();
const dispatched: string[] = [];

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("window", { dispatchEvent: (e: Event) => dispatched.push(e.type) });
  vi.stubGlobal("CustomEvent", class extends Event {});
  oidc.removeUser.mockResolvedValue(undefined);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
  dispatched.length = 0;
});

const authHeader = (call: number): string | null =>
  new Headers(fetchMock.mock.calls[call][1].headers).get("Authorization");

describe("apiFetch 401 handling", () => {
  it("renews silently and retries once with the new token", async () => {
    oidc.getAccessToken.mockResolvedValue("old");
    oidc.renewSilently.mockResolvedValue("new");
    fetchMock.mockResolvedValueOnce(reply(401)).mockResolvedValueOnce(reply(200, [], { "X-Total-Count": "7" }));

    await expect(apiFetch("/branches")).resolves.toEqual({ data: [], total: 7, nextCursor: null });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(authHeader(0)).toBe("Bearer old");
    expect(authHeader(1)).toBe("Bearer new");
    expect(oidc.removeUser).not.toHaveBeenCalled();
    expect(dispatched).toEqual([]);
  });

  it("clears the session when the retry is still 401", async () => {
    oidc.getAccessToken.mockResolvedValue("old");
    oidc.renewSilently.mockResolvedValue("new");
    fetchMock.mockResolvedValueOnce(reply(401)).mockResolvedValueOnce(reply(401));

    await expect(apiFetch("/me")).rejects.toMatchObject({ status: 401 });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(oidc.removeUser).toHaveBeenCalledOnce();
    expect(dispatched).toEqual(["auth:unauthenticated"]);
  });

  it("clears the session without retrying when silent renew fails", async () => {
    oidc.getAccessToken.mockResolvedValue("old");
    oidc.renewSilently.mockResolvedValue(null);
    fetchMock.mockResolvedValueOnce(reply(401));

    await expect(apiFetch("/me")).rejects.toBeInstanceOf(ApiError);
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(oidc.removeUser).toHaveBeenCalledOnce();
    expect(dispatched).toEqual(["auth:unauthenticated"]);
  });

  it("leaves the session alone when no token was sent", async () => {
    oidc.getAccessToken.mockResolvedValue(null);
    fetchMock.mockResolvedValueOnce(reply(401));

    await expect(apiFetch("/me")).rejects.toMatchObject({ status: 401 });
    expect(authHeader(0)).toBeNull();
    expect(oidc.renewSilently).not.toHaveBeenCalled();
    expect(oidc.removeUser).not.toHaveBeenCalled();
    expect(dispatched).toEqual([]);
  });

  it("uses the API detail as the error message", async () => {
    oidc.getAccessToken.mockResolvedValue("t");
    fetchMock.mockResolvedValueOnce(reply(403, { detail: "ممنوع" }));
    await expect(apiFetch("/cases")).rejects.toMatchObject({ status: 403, message: "ممنوع" });
  });

  it("keeps the code of a refusal and drops a code that is not a plain word", async () => {
    oidc.getAccessToken.mockResolvedValue("t");
    fetchMock.mockResolvedValueOnce(reply(409, { detail: "جملة", code: "case_decision_required" }));
    await expect(apiFetch("/cases")).rejects.toMatchObject({ status: 409, message: "جملة", code: "case_decision_required" });
    fetchMock.mockResolvedValueOnce(reply(409, { detail: "جملة" }));
    await expect(apiFetch("/cases")).rejects.toMatchObject({ code: null });
    for (const bad of ["Case Decision", "a".repeat(65), 7, "__proto__x!"]) {
      expect(errorCode({ detail: "x", code: bad })).toBeNull();
    }
    expect(errorCode(null)).toBeNull();
  });

  it("reports an unreachable server as status 0", async () => {
    oidc.getAccessToken.mockResolvedValue("t");
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    await expect(apiFetch("/cases")).rejects.toMatchObject({ status: 0 });
  });
});

describe("buildQuery", () => {
  it("drops empty values and repeats arrays", () => {
    expect(buildQuery({ a: 1, b: "", c: null, d: undefined, e: ["x", "y"], f: false, g: 0 })).toBe(
      "?a=1&e=x&e=y&f=false&g=0",
    );
    expect(buildQuery({})).toBe("");
  });
});

describe("isAuthRoute", () => {
  it.each([
    ["/auth", true],
    ["/auth/callback", true],
    ["/auth/silent-callback", true],
    ["/authors", false],
    ["/dashboard", false],
  ])("%s -> %s", (path, expected) => {
    expect(isAuthRoute(path)).toBe(expected);
  });
});

describe("apiFetch cursor lists", () => {
  it("returns X-Next-Cursor as a number, and null without it or when it is not a positive integer", async () => {
    oidc.getAccessToken.mockResolvedValue("t");
    fetchMock
      .mockResolvedValueOnce(reply(200, [], { "X-Next-Cursor": "41" }))
      .mockResolvedValueOnce(reply(200, []))
      .mockResolvedValueOnce(reply(200, [], { "X-Next-Cursor": "4.5" }))
      .mockResolvedValueOnce(reply(200, [], { "X-Next-Cursor": "0" }));
    await expect(apiFetch("/admin/audit-log?limit=200")).resolves.toMatchObject({ nextCursor: 41 });
    await expect(apiFetch("/admin/audit-log?limit=200&cursor=41")).resolves.toMatchObject({ nextCursor: null });
    await expect(apiFetch("/admin/audit-log?limit=200")).resolves.toMatchObject({ nextCursor: null });
    await expect(apiFetch("/admin/audit-log?limit=200")).resolves.toMatchObject({ nextCursor: null });
  });
});
