import { describe, expect, it, vi } from "vitest";

vi.mock("./oidc", () => ({
  getAccessToken: vi.fn(),
  renewSilently: vi.fn(),
  getUserManager: () => null,
}));

import { ApiError } from "./api";
import { PAGE_SIZE, loadMonth, type PageReader } from "./calendar-api";
import { addDays } from "./datetime";
import ar from "@/i18n/ar.json";
import type { AssetItem } from "@/types";

const DEC = { year: 2026, month: 12 };
const NONE = { region: null, branch: null, kind: null };

function item(id: number, expiry_date: string): AssetItem {
  return {
    id, kind: "balady", number: null, branch_id: 1, branch_code: "DEMO-01", branch_name: "فرع تجريبي",
    region_code: null, issue_date: null, expiry_date, days_left: 0, status: "active", open_case_id: null,
  };
}

/** A fake GET /assets over a sorted list: answers limit/offset and the total, records calls. */
function fakeApi(rows: AssetItem[]) {
  const calls: { limit: number; offset: number }[] = [];
  const read: PageReader = async (params) => {
    const [limit, offset] = [Number(params.get("limit")), Number(params.get("offset"))];
    calls.push({ limit, offset });
    return { data: rows.slice(offset, offset + limit), total: rows.length };
  };
  return { read, calls };
}

/** `count` licenses from `start`, one a day. */
function daily(start: string, count: number, firstId = 1): AssetItem[] {
  return Array.from({ length: count }, (_, i) => item(firstId + i, addDays(start, i) as string));
}

describe("loadMonth (GET /assets for exactly the month)", () => {
  it("reads one page when the month fits", async () => {
    const api = fakeApi(daily("2026-12-01", 31));
    const items = await loadMonth(DEC, NONE, api.read);
    expect(api.calls).toEqual([{ limit: PAGE_SIZE, offset: 0 }]);
    expect(items).toHaveLength(31);
  });

  it("reads forward page by page to the total, with no cap (more than the old 2000)", async () => {
    const crowded = Array.from({ length: PAGE_SIZE * 11 + 7 }, (_, i) => item(i + 1, "2026-12-20"));
    const api = fakeApi(crowded);
    const items = await loadMonth(DEC, NONE, api.read);
    expect(api.calls).toHaveLength(12);
    expect(api.calls.map((c) => c.offset)).toEqual(Array.from({ length: 12 }, (_, i) => i * PAGE_SIZE));
    expect(items).toHaveLength(PAGE_SIZE * 11 + 7);
  });

  it("stops at the total without an extra call when the last page is full", async () => {
    const api = fakeApi(Array.from({ length: PAGE_SIZE * 2 }, (_, i) => item(i + 1, "2026-12-05")));
    await loadMonth(DEC, NONE, api.read);
    expect(api.calls).toEqual([{ limit: PAGE_SIZE, offset: 0 }, { limit: PAGE_SIZE, offset: PAGE_SIZE }]);
  });

  it("keeps the contract's order (expiry, then id) as the API sends it", async () => {
    const rows = [item(9, "2026-12-01"), item(2, "2026-12-02"), item(5, "2026-12-02")];
    const items = await loadMonth(DEC, NONE, fakeApi(rows).read);
    expect(items.map((a) => a.id)).toEqual([9, 2, 5]);
  });

  it("answers an empty month with no items after one call", async () => {
    const api = fakeApi([]);
    expect(await loadMonth(DEC, NONE, api.read)).toEqual([]);
    expect(api.calls).toEqual([{ limit: PAGE_SIZE, offset: 0 }]);
  });

  it("lets an API error through (the screen shows its Arabic message and a retry)", async () => {
    const read: PageReader = async () => {
      throw new ApiError(403, "ليست لديك صلاحية");
    };
    await expect(loadMonth(DEC, NONE, read)).rejects.toMatchObject({ status: 403 });
  });

  it("sends the month's range and filters with every page", async () => {
    const seen: string[] = [];
    const rows = Array.from({ length: PAGE_SIZE + 1 }, (_, i) => item(i + 1, "2024-02-29"));
    const read: PageReader = async (params) => {
      seen.push(params.toString());
      const offset = Number(params.get("offset"));
      return { data: rows.slice(offset, offset + PAGE_SIZE), total: rows.length };
    };
    await loadMonth({ year: 2024, month: 2 }, { region: "RYD", branch: "DEMO-01", kind: "balady" }, read);
    const range = "expires_from=2024-02-01&expires_to=2024-02-29&region=RYD&branch_code=DEMO-01&kind=balady";
    expect(seen).toEqual([`${range}&limit=200&offset=0`, `${range}&limit=200&offset=200`]);
  });
});

describe("the screen's Arabic texts", () => {
  // The calendar.* keys the screen uses; a missing one would show the raw key.
  const keys = [
    "title", "subtitle", "prev", "next", "today", "legend", "gridLabel", "dayLabel", "todayMark", "chipLabel",
    "more", "moreLabel", "dayTitle", "close", "keyboardHint", "thisMonth", "monthTotal", "byKind", "renewing",
    "noneRenewing", "empty", "emptyHint", "region", "allRegions", "noRegion",
    ...["expired", "within30", "within90", "ok"].map((band) => `bands.${band}`),
    ...["sat", "sun", "mon", "tue", "wed", "thu", "fri"].map((day) => `weekdays.${day}`),
  ];

  it.each(keys)("has calendar.%s", (key) => {
    const value = key.split(".").reduce<unknown>((node, part) => (node as Record<string, unknown>)?.[part], ar.calendar);
    expect(typeof value).toBe("string");
  });

  it("has the licenses plural", () => {
    expect(Object.keys(ar.plural.licenses).sort()).toEqual(["few", "many", "one", "other", "two", "zero"]);
  });
});
