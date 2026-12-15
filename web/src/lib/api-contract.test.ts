import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./oidc", () => ({
  getAccessToken: async () => "token",
  renewSilently: async () => null,
  getUserManager: () => null,
}));

import { ApiError, apiFetch, CONTRACT_MESSAGE, INVALID_INPUT_MESSAGE } from "./api";
import { findRoute, ROUTES } from "./api-contract";

const openapi = JSON.parse(readFileSync(fileURLToPath(new URL("../../../openapi.json", import.meta.url)), "utf8")) as {
  paths: Record<string, Record<string, unknown>>;
};

const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();
const logged = vi.fn();
const reply = (body: unknown): Response => new Response(JSON.stringify(body), { status: 200 });

const branch = { id: 1, code: "RYD-001", name: "فرع الرياض", city: "الرياض", municipality: null };
const me = { id: 3, email: "manager@deraah.test", display_name: "مدير", tenant_id: "deraah", roles: [], permissions: ["cases:read"] };

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.spyOn(console, "error").mockImplementation(logged);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.resetAllMocks();
});

async function failure(run: Promise<unknown>): Promise<ApiError> {
  const error = await run.then(
    () => null,
    (cause: unknown) => cause,
  );
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
}

describe("the route table", () => {
  it("names only routes of openapi.json", () => {
    for (const name of Object.keys(ROUTES)) {
      const [method, path] = name.split(" ");
      expect(openapi.paths[`/api/v1${path}`] ?? openapi.paths[path], name).toBeDefined();
      expect((openapi.paths[`/api/v1${path}`] ?? openapi.paths[path])[method.toLowerCase()], name).toBeDefined();
    }
  });

  it("matches a path with ids and a query string, by method", () => {
    expect(findRoute("get", "/cases/12/agent-steps?limit=50")?.name).toBe("GET /cases/{case_id}/agent-steps");
    expect(findRoute("GET", "/cases?state=open&state=closed")?.name).toBe("GET /cases");
    expect(findRoute("PATCH", "/admin/robot-definitions/balady_renew")?.name).toBe("PATCH /admin/robot-definitions/{key}");
    expect(findRoute("DELETE", "/cases/12")).toBeNull();
    expect(findRoute("GET", "/cases/12/extra/more")).toBeNull();
  });
});

describe("answers are checked against the contract", () => {
  it("returns an answer that matches", async () => {
    fetchMock.mockResolvedValue(reply([branch]));
    await expect(apiFetch("/branches")).resolves.toEqual({ data: [branch], total: null, nextCursor: null });
  });

  it("accepts fields the web does not know yet, and drops them", async () => {
    fetchMock.mockResolvedValue(reply({ ...me, department: "التراخيص", roles: [] }));
    const { data } = await apiFetch<Record<string, unknown>>("/me");
    expect(data).toEqual(me);
  });

  it.each([
    ["a missing field", { ...me, permissions: undefined }],
    ["a wrongly typed field", { ...me, id: "3" }],
    ["null where a value is required", { ...me, email: null }],
    ["another shape", [me]],
    ["no body", null],
  ])("refuses %s with the Arabic contract message", async (_name, body) => {
    fetchMock.mockResolvedValue(reply(body));
    const error = await failure(apiFetch("/me"));
    expect(error.message).toBe(CONTRACT_MESSAGE);
    expect(error.message).toMatch(/[؀-ۿ]/);
    expect(error.status).toBe(200);
  });

  it("refuses one bad item of a list", async () => {
    fetchMock.mockResolvedValue(reply([branch, { ...branch, id: null }]));
    expect((await failure(apiFetch("/branches"))).message).toBe(CONTRACT_MESSAGE);
  });

  it("logs the route and the field, never a value", async () => {
    fetchMock.mockResolvedValue(reply({ ...me, id: "secret-id-value", email: 5 }));
    await failure(apiFetch("/me?x=private-query"));
    const text = JSON.stringify(logged.mock.calls);
    expect(text).toContain("GET /me");
    expect(text).toContain('"field":"id"');
    for (const hidden of ["secret-id-value", "private-query", "manager@deraah.test", "token"]) expect(text).not.toContain(hidden);
  });

  it("does not log a key the server chose (a map's key), only field names", async () => {
    const summary = { cases_by_state: { "someone@deraah.test": "many" } };
    fetchMock.mockResolvedValue(reply(summary));
    await failure(apiFetch("/dashboard/summary"));
    const text = JSON.stringify(logged.mock.calls);
    expect(text).toContain("GET /dashboard/summary");
    expect(text).not.toContain("someone@deraah.test");
  });

  it("refuses a route that is not in the table, before anything is sent", async () => {
    expect((await failure(apiFetch("/licenses"))).message).toBe(CONTRACT_MESSAGE);
    expect((await failure(apiFetch("/cases/3", { method: "DELETE" }))).message).toBe(CONTRACT_MESSAGE);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("returns null for a route whose answer has no body", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    await expect(apiFetch("/robot-runs/4/cancel", { method: "POST" })).resolves.toEqual({ data: null, total: null, nextCursor: null });
  });

  it("keeps the API's own error for a failed request", async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ detail: "هذه الحالة غير موجودة" }), { status: 404 }));
    const error = await failure(apiFetch("/cases/9"));
    expect(error.status).toBe(404);
    expect(error.message).toBe("هذه الحالة غير موجودة");
  });
});

describe("JSON bodies are checked before they are sent", () => {
  const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

  it("sends nothing when the body does not fit the contract", async () => {
    const error = await failure(apiFetch("/tasks/5/complete", post({ note: "x".repeat(2001) })));
    expect(error.status).toBe(422);
    expect(error.message).toBe(INVALID_INPUT_MESSAGE);
    expect((await failure(apiFetch("/tasks/5/decide", post({ decision: "maybe" })))).status).toBe(422);
    expect((await failure(apiFetch("/tasks/5/decide", { method: "POST", body: "{not json" }))).status).toBe(422);
    expect((await failure(apiFetch("/tasks/5/decide", { method: "POST" }))).status).toBe(422);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
