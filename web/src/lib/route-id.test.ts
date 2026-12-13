import { describe, expect, it } from "vitest";

import { MAX_DB_ID, parseRouteId } from "./route-id";

describe("parseRouteId", () => {
  it.each([["1", 1], ["42", 42], [String(MAX_DB_ID), MAX_DB_ID]])("accepts %s", (raw, id) => {
    expect(parseRouteId(raw)).toBe(id);
  });

  it.each([
    "abc", "", "0", "-1", "1.5", "1.0", "1e3", "0x10", " 12", "12 ", "012", "١٢", "12abc",
    "2147483648", "99999999999", "NaN", "Infinity", "1/2", "%31",
  ])("refuses %j", (raw) => {
    expect(parseRouteId(raw)).toBeNull();
  });
});
