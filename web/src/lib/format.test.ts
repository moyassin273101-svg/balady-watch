import { describe, expect, it } from "vitest";

import { parseLocalDate } from "./format";

describe("parseLocalDate", () => {
  it("reads YYYY-MM-DD as a local date, not UTC", () => {
    const d = parseLocalDate("2026-12-09");
    expect([d.getFullYear(), d.getMonth(), d.getDate()]).toEqual([2026, 11, 9]);
  });
});
