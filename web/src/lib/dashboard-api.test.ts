import { afterEach, describe, expect, it, vi } from "vitest";

const apiFetch = vi.fn();
vi.mock("./api", () => ({ apiFetch: (path: string) => apiFetch(path) }));

import { loadActions, loadDashboard } from "./dashboard-api";

const counts = (n: number) => ({ suspended: 0, cancelled: 0, expired: n, d0_30: 0, d31_60: 0, d61_90: 0, valid: 1 });
const group = (key: string, expired: number) => ({ key, label: key, counts: counts(expired), total: expired + 1 });
const dashboard = (regions: ReturnType<typeof group>[]) => ({ by_region: regions, by_kind: [group("signboard", 0), group("balady", 3)] });

afterEach(() => vi.resetAllMocks());

describe("loadDashboard", () => {
  it("without a region: one request, regions and kinds most urgent first", async () => {
    apiFetch.mockResolvedValueOnce({ data: dashboard([group("A", 1), group("-", 4)]) });
    const data = await loadDashboard(null);
    expect(apiFetch.mock.calls).toEqual([["/dashboard/licenses"]]);
    expect(data.regions.map((g) => g.key)).toEqual(["-", "A"]);
    expect(data.dashboard.by_kind.map((g) => g.key)).toEqual(["balady", "signboard"]);
  });

  it("with a region: the counts of that region, the region list from an unfiltered answer", async () => {
    apiFetch.mockImplementation(async (path: string) => ({
      data: path.includes("region=") ? dashboard([group("-", 4)]) : dashboard([group("A", 1), group("-", 4)]),
    }));
    const data = await loadDashboard("-");
    expect(apiFetch.mock.calls.map(([path]) => path).sort()).toEqual(["/dashboard/licenses", "/dashboard/licenses?region=-"]);
    expect(data.dashboard.by_region.map((g) => g.key)).toEqual(["-"]);
    expect(data.regions.map((g) => g.key)).toEqual(["-", "A"]);
  });
});

describe("loadActions", () => {
  it("asks the server for one page of ten", async () => {
    apiFetch.mockResolvedValue({ data: { as_of: "2026-12-16", items: [], total: 0 } });
    await loadActions(null, 1);
    await loadActions("R1", 3);
    expect(apiFetch.mock.calls).toEqual([["/dashboard/actions?limit=10&offset=0"], ["/dashboard/actions?region=R1&limit=10&offset=20"]]);
  });
});
