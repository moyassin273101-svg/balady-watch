import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/oidc", () => ({
  getAccessToken: async () => "token",
  renewSilently: async () => null,
  getUserManager: () => null,
}));

import { dataProvider } from "./hybrid-data-provider";
import { CONTRACT_MESSAGE, INVALID_INPUT_MESSAGE } from "@/lib/api";

const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();
const eq = (field: string, value: unknown) => ({ field, operator: "eq" as const, value });

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  fetchMock.mockResolvedValue(new Response("[]", { status: 200, headers: { "X-Total-Count": "0" } }));
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.resetAllMocks();
});

describe("list filters are checked before the request", () => {
  it("sends valid case filters", async () => {
    await dataProvider.getList({ resource: "cases", filters: [eq("state", "escalated"), eq("asset_kind", "balady")] });
    expect(fetchMock.mock.calls[0][0]).toContain("/cases?state=escalated&asset_kind=balady&limit=");
  });

  it("sends a dashboard card's band and region («بدون منطقة» is -) as they are", async () => {
    await dataProvider.getList({ resource: "assets", filters: [eq("band", "d31_60"), eq("region", "-")] });
    expect(fetchMock.mock.calls[0][0]).toContain("/assets?region=-&band=d31_60&include_archived=false&limit=");
  });

  it.each([
    ["assets", eq("band", "soon")],
    ["cases", eq("state", "lost")],
    ["cases", eq("branch_code", "b".repeat(65))],
    ["assets", eq("q", "x".repeat(101))],
    ["assets", eq("expires_within", 99999)],
  ])("sends nothing for %s with %o", async (resource, filter) => {
    await expect(dataProvider.getList({ resource, filters: [filter] })).rejects.toMatchObject({
      status: 422,
      message: INVALID_INPUT_MESSAGE,
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("a malformed answer is an error, never an empty screen", () => {
  it("rejects a case list whose item misses a field", async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify([{ id: 1, ref: "BW-CASE-000001" }]), { status: 200 }));
    await expect(dataProvider.getList({ resource: "cases" })).rejects.toMatchObject({ message: CONTRACT_MESSAGE });
  });

  it("rejects a case detail of the wrong type", async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ id: "1" }), { status: 200 }));
    await expect(dataProvider.getOne({ resource: "cases", id: 1 })).rejects.toMatchObject({ message: CONTRACT_MESSAGE });
  });

  it("rejects a dashboard summary that is not one", async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ total: "many" }), { status: 200 }));
    await expect(dataProvider.custom!({ url: "/dashboard/summary", method: "get" })).rejects.toMatchObject({ message: CONTRACT_MESSAGE });
  });
});
