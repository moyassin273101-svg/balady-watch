import { describe, expect, it, vi } from "vitest";

vi.mock("./oidc", () => ({
  getAccessToken: vi.fn(),
  renewSilently: vi.fn(),
  getUserManager: () => null,
}));

import { ApiError } from "./api";
import { MAX_PAGES, PAGE_SIZE, loadMonth, type PageReader } from "./calendar-api";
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

describe("loadMonth (GET /assets read from the end)", () => {
  it("reads the total, then one page when everything fits", async () => {
    const api = fakeApi(daily("2026-11-20", 30));
    const month = await loadMonth(DEC, "2026-12-01", NONE, api.read);
    expect(api.calls).toEqual([{ limit: 1, offset: 0 }, { limit: 30, offset: 0 }]);
    expect(month.partial).toBe(false);
    expect(month.items).toHaveLength(30);
  });

  it("reads backwards from the end and stops at the month's first day", async () => {
    // 1000 licenses that expired before December, then 31 in December.
    const api = fakeApi([...daily("2023-01-01", 1000), ...daily("2026-12-01", 31, 5000)]);
    const month = await loadMonth(DEC, "2026-12-01", NONE, api.read);
    expect(api.calls).toEqual([{ limit: 1, offset: 0 }, { limit: PAGE_SIZE, offset: 831 }]);
    expect(month.items.filter((a) => a.expiry_date.startsWith("2026-12"))).toHaveLength(31);
    expect(month.partial).toBe(false);
  });

  it("keeps going while a page is still inside the month", async () => {
    const busy = Array.from({ length: 450 }, (_, i) => item(i + 1, "2026-12-15"));
    const api = fakeApi([...daily("2026-11-01", 5, 9000), ...busy]);
    const month = await loadMonth(DEC, "2026-12-01", NONE, api.read);
    expect(api.calls.slice(1)).toEqual([
      { limit: 200, offset: 255 },
      { limit: 200, offset: 55 },
      { limit: 55, offset: 0 },
    ]);
    expect(month.items.filter((a) => a.expiry_date === "2026-12-15")).toHaveLength(450);
  });

  it("stops after MAX_PAGES and marks the month partial", async () => {
    const crowded = Array.from({ length: PAGE_SIZE * (MAX_PAGES + 1) }, (_, i) => item(i + 1, "2026-12-20"));
    const api = fakeApi(crowded);
    const month = await loadMonth(DEC, "2026-12-01", NONE, api.read);
    expect(api.calls).toHaveLength(1 + MAX_PAGES);
    expect(month.partial).toBe(true);
    expect(month.items).toHaveLength(PAGE_SIZE * MAX_PAGES);
  });

  it("answers an empty month with no items and no second call", async () => {
    const api = fakeApi([]);
    expect(await loadMonth(DEC, "2026-12-01", NONE, api.read)).toEqual({ items: [], partial: false });
    expect(api.calls).toEqual([{ limit: 1, offset: 0 }]);
  });

  it("lets an API error through (the screen shows its Arabic message and a retry)", async () => {
    const read: PageReader = async () => {
      throw new ApiError(403, "ليست لديك صلاحية");
    };
    await expect(loadMonth(DEC, "2026-12-01", NONE, read)).rejects.toMatchObject({ status: 403 });
  });

  it("sends the month's filters with every page", async () => {
    const seen: string[] = [];
    const read: PageReader = async (params) => (seen.push(params.toString()), { data: [], total: 0 });
    await loadMonth(DEC, "2026-12-22", { region: "RYD", branch: "DEMO-01", kind: "balady" }, read);
    expect(seen).toEqual(["expires_within=9&region=RYD&branch_code=DEMO-01&kind=balady&limit=1&offset=0"]);
  });
});

describe("the screen's Arabic texts", () => {
  // The calendar.* keys the screen uses; a missing one would show the raw key.
  const keys = [
    "title", "subtitle", "prev", "next", "today", "legend", "gridLabel", "dayLabel", "todayMark", "chipLabel",
    "more", "moreLabel", "dayTitle", "close", "keyboardHint", "thisMonth", "monthTotal", "byKind", "renewing",
    "noneRenewing", "empty", "emptyHint", "partial", "region", "allRegions", "noRegion",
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
