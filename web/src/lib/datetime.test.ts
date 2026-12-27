import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { apiTime, formatDate, formatDateTime, parseApiDate, parseApiDateTime, riyadhTime } from "./datetime";

// A device far from Riyadh: results must not depend on the device's time zone.
const deviceTz = process.env.TZ;
beforeAll(() => {
  process.env.TZ = "America/New_York";
});
afterAll(() => {
  process.env.TZ = deviceTz;
});

describe("parseApiDateTime", () => {
  it("runs on a device that is not in Riyadh or UTC", () => {
    expect(new Date(2026, 11, 5).getTimezoneOffset()).toBe(300);
  });

  it("reads text without an offset as UTC, not device time", () => {
    expect(parseApiDateTime("2026-12-05T23:54:28.657")?.toISOString()).toBe("2026-12-05T23:54:28.657Z");
    expect(parseApiDateTime("2026-12-05T21:00:00")?.toISOString()).toBe("2026-12-05T21:00:00.000Z");
    expect(parseApiDateTime("2026-12-05T21:00")?.toISOString()).toBe("2026-12-05T21:00:00.000Z");
  });

  it("reads Z and explicit offsets as they are", () => {
    expect(parseApiDateTime("2026-12-05T21:00:00Z")?.toISOString()).toBe("2026-12-05T21:00:00.000Z");
    expect(parseApiDateTime("2026-12-05T21:00:00+00:00")?.toISOString()).toBe("2026-12-05T21:00:00.000Z");
    expect(parseApiDateTime("2026-12-06T00:00:00+03:00")?.toISOString()).toBe("2026-12-05T21:00:00.000Z");
    expect(parseApiDateTime("2026-12-05T21:00:00.123456+00:00")?.toISOString()).toBe("2026-12-05T21:00:00.123Z");
  });

  it("cuts fractional seconds to milliseconds without rounding", () => {
    expect(parseApiDateTime("2026-12-05T23:54:28.657164")?.toISOString()).toBe("2026-12-05T23:54:28.657Z");
    expect(parseApiDateTime("2026-12-05T23:54:28.999999Z")?.toISOString()).toBe("2026-12-05T23:54:28.999Z");
    expect(parseApiDateTime("2026-12-05T23:54:28.6")?.toISOString()).toBe("2026-12-05T23:54:28.600Z");
    expect(parseApiDateTime("2026-12-05T23:54:28")?.toISOString()).toBe("2026-12-05T23:54:28.000Z");
    expect(parseApiDateTime("2026-12-05T23:54:28.657164+00:00")?.toISOString()).toBe("2026-12-05T23:54:28.657Z");
  });

  it("normalizes a lowercase z and an offset without a colon", () => {
    expect(parseApiDateTime("2026-12-05T21:00:00z")?.toISOString()).toBe("2026-12-05T21:00:00.000Z");
    expect(parseApiDateTime("2026-12-06T00:00:00+0300")?.toISOString()).toBe("2026-12-05T21:00:00.000Z");
  });

  it("returns null for missing or invalid values without throwing", () => {
    for (const value of [null, undefined, "", "  ", "not a date", "2026-12-05", "2026-13-40T25:00:00", "05/12/2026 21:00", "2026-12-05T21:00.5"]) {
      expect(parseApiDateTime(value)).toBeNull();
    }
    expect(apiTime(null)).toBeNull();
    expect(apiTime("2026-12-05T21:00:00")).toBe(Date.UTC(2026, 11, 5, 21));
  });
});

describe("parseApiDate", () => {
  it("reads a date as that calendar day, with no time zone shift", () => {
    expect(parseApiDate("2026-12-13")?.toISOString()).toBe("2026-12-13T00:00:00.000Z");
  });

  it("returns null for missing, impossible or datetime values", () => {
    for (const value of [null, undefined, "", "2026-02-30", "2026-12-13T00:00:00", "13/12/2026"]) {
      expect(parseApiDate(value)).toBeNull();
    }
  });
});

describe("formatDateTime", () => {
  it("shows 21:00 UTC without an offset as 6 December 00:00 in Riyadh", () => {
    expect(formatDateTime("2026-12-05T21:00:00")).toBe("6 ديسمبر، 12:00 ص");
  });

  it("shows the same with Z or +00:00 (before and after the backend adds the offset)", () => {
    expect(formatDateTime("2026-12-05T21:00:00Z")).toBe("6 ديسمبر، 12:00 ص");
    expect(formatDateTime("2026-12-05T21:00:00+00:00")).toBe("6 ديسمبر، 12:00 ص");
  });

  it("puts 21:30 UTC on the next day in Riyadh", () => {
    expect(formatDateTime("2026-12-05T21:30:00")).toBe("6 ديسمبر، 12:30 ص");
    expect(formatDateTime("2026-12-05T20:59:00")).toBe("5 ديسمبر، 11:59 م");
  });

  it("shows a dash for an invalid value", () => {
    expect(formatDateTime("garbage")).toBe("—");
  });
});

describe("formatDate", () => {
  it("shows the API date unchanged on any device", () => {
    expect(formatDate("2026-12-13")).toBe("13 ديسمبر 2026");
    expect(formatDate("2026-01-01")).toBe("1 يناير 2026");
  });

  it("shows a dash for an invalid value", () => {
    expect(formatDate("2026-02-30")).toBe("—");
  });
});

describe("riyadhTime", () => {
  it("gives the Riyadh clock with seconds, whatever the device's time zone", () => {
    expect(riyadhTime(new Date(Date.UTC(2026, 11, 27, 5, 38, 9)))).toBe("08:38:09");
    expect(riyadhTime(new Date(Date.UTC(2026, 11, 27, 21, 0, 0)))).toBe("00:00:00");
  });
});
