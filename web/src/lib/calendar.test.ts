import { describe, expect, it } from "vitest";

import {
  FIRST_MONTH,
  LAST_MONTH,
  calendarHref,
  expiryBand,
  groupByDay,
  monthBounds,
  monthGrid,
  monthQuery,
  monthSummary,
  moveFocus,
  overflow,
  parseMonthParam,
  readFilters,
  readMonth,
  regionOptions,
  shiftMonth,
} from "./calendar";
import { addDays, daysBetween, daysInMonth, riyadhToday, weekColumn } from "./datetime";
import { zGetAssetsAssetsGetQuery } from "@/schemas/generated/zod.gen";
import type { AssetItem } from "@/types";

const NONE = { region: null, branch: null, kind: null };

function asset(id: number, expiry_date: string, extra: Partial<AssetItem> = {}): AssetItem {
  return {
    id,
    kind: "balady",
    number: null,
    branch_id: 1,
    branch_code: "DEMO-01",
    branch_name: "فرع تجريبي",
    region_code: null,
    issue_date: null,
    expiry_date,
    days_left: 10,
    status: "active",
    open_case_id: null,
    ...extra,
  };
}

describe("month grid", () => {
  it("starts every week on Saturday", () => {
    // 1 December 2026 is a Tuesday: Saturday-first puts it in the fourth column.
    const grid = monthGrid({ year: 2026, month: 12 });
    expect(grid[0]).toEqual([null, null, null, "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]);
    expect(weekColumn("2026-12-05")).toBe(0); // Saturday
    expect(weekColumn("2026-12-04")).toBe(6); // Friday
    // August 2026 starts on a Saturday: no padding before the 1st.
    expect(monthGrid({ year: 2026, month: 8 })[0][0]).toBe("2026-08-01");
  });

  it("has full weeks and every day of the month once", () => {
    for (const [year, month, days] of [[2026, 1, 31], [2026, 4, 30], [2026, 2, 28], [2026, 12, 31]] as const) {
      const grid = monthGrid({ year, month });
      expect(grid.every((week) => week.length === 7)).toBe(true);
      const cells = grid.flat().filter((d) => d !== null);
      expect(cells).toHaveLength(days);
      expect(cells[0]).toBe(monthBounds({ year, month }).first);
      expect(cells.at(-1)).toBe(monthBounds({ year, month }).last);
    }
  });

  it("knows leap years", () => {
    expect(daysInMonth(2028, 2)).toBe(29);
    expect(daysInMonth(2026, 2)).toBe(28);
    expect(daysInMonth(2000, 2)).toBe(29);
    expect(daysInMonth(2100, 2)).toBe(28);
    expect(monthGrid({ year: 2028, month: 2 }).flat()).toContain("2028-02-29");
  });

  it("moves between months across the year end", () => {
    expect(shiftMonth({ year: 2026, month: 12 }, 1)).toEqual({ year: 2027, month: 1 });
    expect(shiftMonth({ year: 2027, month: 1 }, -1)).toEqual({ year: 2026, month: 12 });
    expect(shiftMonth({ year: 2026, month: 3 }, -14)).toEqual({ year: 2025, month: 1 });
  });
});

describe("calendar-day helpers", () => {
  it("adds days and counts between days across months and leap days", () => {
    expect(addDays("2028-02-28", 1)).toBe("2028-02-29");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(daysBetween("2026-12-22", "2027-01-31")).toBe(40);
    expect(daysBetween("2026-12-22", "2026-11-30")).toBe(-22);
    expect(addDays("2026-02-30", 1)).toBeNull();
  });

  it("reads today in Riyadh, whatever the device's zone", () => {
    // 21:30 UTC on the 21st is already the 22nd in Riyadh (UTC+3).
    expect(riyadhToday(new Date(Date.UTC(2026, 11, 21, 21, 30)))).toBe("2026-12-22");
    expect(riyadhToday(new Date(Date.UTC(2026, 11, 21, 20, 59)))).toBe("2026-12-21");
  });
});

describe("keyboard moves", () => {
  const dec = { year: 2026, month: 12 };

  it("follows RTL arrows, weeks and the week's ends", () => {
    expect(moveFocus("2026-12-10", "ArrowLeft", dec)).toBe("2026-12-11");
    expect(moveFocus("2026-12-10", "ArrowRight", dec)).toBe("2026-12-09");
    expect(moveFocus("2026-12-10", "ArrowDown", dec)).toBe("2026-12-17");
    expect(moveFocus("2026-12-10", "ArrowUp", dec)).toBe("2026-12-03");
    expect(moveFocus("2026-12-10", "Home", dec)).toBe("2026-12-05"); // Saturday
    expect(moveFocus("2026-12-10", "End", dec)).toBe("2026-12-11"); // Friday
  });

  it("stays inside the month", () => {
    expect(moveFocus("2026-12-31", "ArrowLeft", dec)).toBeNull();
    expect(moveFocus("2026-12-02", "ArrowUp", dec)).toBeNull();
    expect(moveFocus("2026-12-02", "Home", dec)).toBe("2026-12-01");
    expect(moveFocus("2026-12-30", "End", dec)).toBe("2026-12-31");
    expect(moveFocus("2026-12-10", "a", dec)).toBeNull();
  });
});

describe("grouping and overflow", () => {
  it("groups the month's licenses by expiry day and drops other months", () => {
    const days = groupByDay(
      [asset(1, "2026-11-30"), asset(2, "2026-12-05"), asset(3, "2026-12-05"), asset(4, "2026-12-31"), asset(5, "2027-01-01")],
      { year: 2026, month: 12 },
    );
    expect([...days.keys()]).toEqual(["2026-12-05", "2026-12-31"]);
    expect(days.get("2026-12-05")?.map((a) => a.id)).toEqual([2, 3]);
  });

  it("keeps a crowded day whole and in the API's order (no cap on a month)", () => {
    const crowded = Array.from({ length: 20_000 }, (_, i) => asset(i + 1, "2026-12-15"));
    const day = groupByDay(crowded, { year: 2026, month: 12 }).get("2026-12-15") ?? [];
    expect(day).toHaveLength(20_000);
    expect(day[0].id).toBe(1);
    expect(day[19_999].id).toBe(20_000);
  });

  it("shows up to three chips and +N for the rest", () => {
    expect(overflow([1, 2])).toEqual({ shown: [1, 2], more: 0 });
    expect(overflow([1, 2, 3])).toEqual({ shown: [1, 2, 3], more: 0 });
    expect(overflow([1, 2, 3, 4, 5])).toEqual({ shown: [1, 2, 3], more: 2 });
  });

  it("bands a chip by the server's days left", () => {
    expect([-1, 0, 30, 31, 90, 91].map(expiryBand)).toEqual(["expired", "within30", "within30", "within90", "within90", "ok"]);
  });

  it("sums the month by kind and lists the licenses in renewal", () => {
    const days = groupByDay(
      [
        asset(1, "2026-12-01", { kind: "civil_defense" }),
        asset(2, "2026-12-02", { status: "in_renewal" }),
        asset(3, "2026-12-03", { status: "renewing" }),
      ],
      { year: 2026, month: 12 },
    );
    const summary = monthSummary(days);
    expect(summary.byKind).toEqual([["balady", 2], ["civil_defense", 1]]);
    expect(summary.renewing.map((a) => a.id)).toEqual([2, 3]);
    expect(monthSummary(new Map())).toEqual({ byKind: [], renewing: [] });
  });
});

describe("filters in the address bar", () => {
  it("round-trips the month and the filters", () => {
    const href = calendarHref({ year: 2027, month: 3 }, { region: "RYD", branch: "DEMO-01", kind: "balady" });
    expect(href).toBe("/calendar?month=2027-03&region=RYD&branch=DEMO-01&kind=balady");
    const params = new URL(href, "http://x").searchParams;
    expect(parseMonthParam(params.get("month"))).toEqual({ year: 2027, month: 3 });
    expect(readFilters(params)).toEqual({ region: "RYD", branch: "DEMO-01", kind: "balady" });
    expect(calendarHref({ year: 2026, month: 12 }, NONE)).toBe("/calendar?month=2026-12");
  });

  it("offers the regions of the user's branches once each, and «no region» when a branch has none", () => {
    const branch = (code: string, region: { id: number; code: string; name: string } | null) =>
      ({ id: 1, code, name: code, city: null, municipality: null, region }) as unknown as import("@/types").BranchOut;
    const riyadh = { id: 1, code: "RYD", name: "الرياض" };
    const options = regionOptions([branch("A", riyadh), branch("B", riyadh), branch("C", null), branch("D", { id: 2, code: "JED", name: "جدة" })]);
    expect(options).toEqual([{ code: "RYD", name: "الرياض" }, { code: "JED", name: "جدة" }, { code: "-", name: null }]);
  });

  it("drops values the API would refuse", () => {
    const params = new URLSearchParams({ region: "<script>", branch: "x".repeat(65), kind: "passport", month: "2026-13" });
    expect(readFilters(params)).toEqual(NONE);
    expect(parseMonthParam(params.get("month"))).toBeNull();
    expect(parseMonthParam("1999-12")).toBeNull();
    expect(readFilters(new URLSearchParams({ region: "-" })).region).toBe("-");
  });
});

describe("the months the calendar opens", () => {
  it("opens any asked month from 2000-01 to 2100-12, past ones too, else today's month", () => {
    expect(readMonth("2027-03", "2026-12-22")).toEqual({ year: 2027, month: 3 });
    expect(readMonth("2000-01", "2026-12-22")).toEqual(FIRST_MONTH);
    expect(readMonth("2019-06", "2026-12-22")).toEqual({ year: 2019, month: 6 });
    expect(readMonth("2040-01", "2026-12-22")).toEqual({ year: 2040, month: 1 });
    expect(readMonth("2100-12", "2026-12-22")).toEqual(LAST_MONTH);
    expect(readMonth("2101-01", "2026-12-22")).toEqual({ year: 2026, month: 12 });
    expect(readMonth("1999-12", "2026-12-22")).toEqual({ year: 2026, month: 12 });
    expect(readMonth(null, "2026-12-22")).toEqual({ year: 2026, month: 12 });
  });
});

describe("the month's range", () => {
  it("runs from the first to the last day of the month", () => {
    expect(monthBounds({ year: 2026, month: 12 })).toEqual({ first: "2026-12-01", last: "2026-12-31" });
    expect(monthBounds({ year: 2027, month: 4 })).toEqual({ first: "2027-04-01", last: "2027-04-30" });
  });

  it("ends February on the 29th in a leap year only (2028 and 2000, not 2027 or 2100)", () => {
    expect(monthBounds({ year: 2028, month: 2 }).last).toBe("2028-02-29");
    expect(monthBounds({ year: 2000, month: 2 }).last).toBe("2000-02-29");
    expect(monthBounds({ year: 2027, month: 2 }).last).toBe("2027-02-28");
    expect(monthBounds({ year: 2100, month: 2 }).last).toBe("2100-02-28");
  });

  it("takes the month from Riyadh's date, not the device's or UTC's", () => {
    // 21:30 UTC on 31 December is 00:30 on 1 January in Riyadh (UTC+3).
    const today = riyadhToday(new Date("2026-12-31T21:30:00Z"));
    expect(today).toBe("2027-01-01");
    expect(monthBounds(readMonth(null, today))).toEqual({ first: "2027-01-01", last: "2027-01-31" });
    // 20:59 UTC is still the 31st in Riyadh.
    expect(readMonth(null, riyadhToday(new Date("2026-12-31T20:59:00Z")))).toEqual({ year: 2026, month: 12 });
  });
});

describe("the month's GET /assets query", () => {
  const filters = { region: "RYD", branch: "DEMO-01", kind: "balady" };

  it("asks for exactly the month with expires_from / expires_to, and the filters", () => {
    const q = monthQuery({ year: 2027, month: 1 }, filters);
    expect(Object.fromEntries(q)).toEqual({
      expires_from: "2027-01-01",
      expires_to: "2027-01-31",
      region: "RYD",
      branch_code: "DEMO-01",
      kind: "balady",
    });
  });

  it("asks a past month the same way (no expired / expires_within)", () => {
    expect(Object.fromEntries(monthQuery({ year: 2024, month: 2 }, NONE))).toEqual({
      expires_from: "2024-02-01",
      expires_to: "2024-02-29",
    });
  });

  it("sends only values the generated query schema accepts", () => {
    const q = Object.fromEntries(monthQuery({ year: 2100, month: 12 }, filters));
    expect(zGetAssetsAssetsGetQuery.safeParse(q).success).toBe(true);
  });
});
