import { describe, expect, it } from "vitest";

import { translate } from "@/i18n/provider";
import { daysLeftText, dueText, durationText } from "./time-text";

const HOUR = 60 * 60 * 1000;

describe("daysLeftText", () => {
  it("covers future, today and expired", () => {
    expect(daysLeftText(12, translate)).toBe("متبقٍ 12 يوم");
    expect(daysLeftText(0, translate)).toBe("ينتهي اليوم");
    expect(daysLeftText(-3, translate)).toBe("منتهٍ منذ 3 يوم");
  });
});

describe("durationText", () => {
  it("picks days, hours or minutes", () => {
    expect(durationText(2 * 24 * HOUR, translate)).toBe("2 يوم");
    expect(durationText(5 * HOUR, translate)).toBe("5 ساعة");
    expect(durationText(10 * 60 * 1000, translate)).toBe("10 دقيقة");
    expect(durationText(1000, translate)).toBe("1 دقيقة");
  });
});

describe("dueText", () => {
  const now = new Date("2026-12-05T12:00:00Z");
  it("says due-in or overdue", () => {
    expect(dueText("2026-12-05T17:00:00Z", now, translate)).toBe("الموعد خلال 5 ساعة");
    expect(dueText("2026-12-04T12:00:00Z", now, translate)).toBe("متأخرة 1 يوم");
  });
});
