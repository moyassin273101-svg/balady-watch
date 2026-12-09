import { describe, expect, it } from "vitest";

import { translate } from "@/i18n/provider";
import { countText, daysLeftText, dueText, durationText } from "./time-text";

const HOUR = 60 * 60 * 1000;

describe("countText (Arabic number agreement)", () => {
  it.each([
    [1, "يوم واحد"],
    [2, "يومان"],
    [3, "3 أيام"],
    [10, "10 أيام"],
    [11, "11 يومًا"],
    [99, "99 يومًا"],
    [100, "100 يوم"],
  ])("%i days -> %s", (n, text) => {
    expect(countText("plural.days", n, translate)).toBe(text);
  });

  it("handles hours, minutes and times", () => {
    expect(countText("plural.hours", 5, translate)).toBe("5 ساعات");
    expect(countText("plural.minutes", 2, translate)).toBe("دقيقتان");
    expect(countText("plural.times", 1, translate)).toBe("مرة واحدة");
  });

  it.each([
    [0, "لا توجد مهام مفتوحة"],
    [1, "مهمة واحدة مفتوحة"],
    [2, "مهمتان مفتوحتان"],
    [3, "3 مهام مفتوحة"],
    [11, "11 مهمة مفتوحة"],
    [100, "100 مهمة مفتوحة"],
  ])("%i open tasks -> %s", (n, text) => {
    expect(countText("plural.openTasks", n, translate)).toBe(text);
  });
});

describe("daysLeftText", () => {
  it("covers future, today and expired", () => {
    expect(daysLeftText(12, translate)).toBe("المتبقي 12 يومًا");
    expect(daysLeftText(0, translate)).toBe("ينتهي اليوم");
    expect(daysLeftText(-3, translate)).toBe("منتهٍ، مضى 3 أيام");
  });
});

describe("durationText", () => {
  it("picks days, hours or minutes", () => {
    expect(durationText(2 * 24 * HOUR, translate)).toBe("يومان");
    expect(durationText(5 * HOUR, translate)).toBe("5 ساعات");
    expect(durationText(10 * 60 * 1000, translate)).toBe("10 دقائق");
    expect(durationText(1000, translate)).toBe("دقيقة واحدة");
  });

  it("chooses the unit after rounding at unit boundaries", () => {
    expect(durationText(23.6 * HOUR, translate)).toBe("يوم واحد");
    expect(durationText(59.7 * 60 * 1000, translate)).toBe("ساعة واحدة");
    expect(durationText(23.4 * HOUR, translate)).toBe("23 ساعة");
    expect(durationText(59.4 * 60 * 1000, translate)).toBe("59 دقيقة");
    expect(durationText(35.5 * HOUR, translate)).toBe("يوم واحد");
    expect(durationText(36 * HOUR, translate)).toBe("يومان");
  });
});

describe("dueText", () => {
  const now = new Date("2026-12-05T12:00:00Z");
  it("says due-in or overdue", () => {
    expect(dueText("2026-12-05T17:00:00Z", now, translate)).toBe("المتبقي على الموعد 5 ساعات");
    expect(dueText("2026-12-04T12:00:00Z", now, translate)).toBe("التأخير يوم واحد");
  });

  it("reads a due time without an offset as UTC (API before the backend adds Z)", () => {
    expect(dueText("2026-12-05T17:00:00", now, translate)).toBe("المتبقي على الموعد 5 ساعات");
    expect(dueText("2026-12-05T11:00:00", now, translate)).toBe("التأخير ساعة واحدة");
  });

  it("shows a dash for an invalid due time", () => {
    expect(dueText("garbage", now, translate)).toBe("—");
  });
});
