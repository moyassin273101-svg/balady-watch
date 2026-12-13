import { describe, expect, it } from "vitest";

import { panelErrorMessage, panelState } from "./panel-state";

describe("panelState", () => {
  it("is empty only after a request that succeeded with nothing", () => {
    expect(panelState({ isLoading: false, isError: false, count: 0 })).toBe("empty");
  });

  it("is never empty when the request failed", () => {
    expect(panelState({ isLoading: false, isError: true, count: 0 })).toBe("error");
    expect(panelState({ isLoading: true, isError: true, count: 0 })).toBe("error");
  });

  it("is loading while the first answer is awaited", () => {
    expect(panelState({ isLoading: true, isError: false, count: 0 })).toBe("loading");
  });

  it("shows the items it has, whatever the request did", () => {
    expect(panelState({ isLoading: false, isError: false, count: 2 })).toBe("ready");
    expect(panelState({ isLoading: false, isError: true, count: 1 })).toBe("ready");
    expect(panelState({ isLoading: true, isError: false, count: 1 })).toBe("ready");
  });
});

describe("panelErrorMessage", () => {
  it("keeps the API's message", () => {
    expect(panelErrorMessage(new Error("تعذّر الاتصال بالخادم."), "x")).toBe("تعذّر الاتصال بالخادم.");
    expect(panelErrorMessage({ message: "حدث خطأ في الخادم.", statusCode: 500 }, "x")).toBe("حدث خطأ في الخادم.");
  });

  it("falls back to the panel's own text", () => {
    expect(panelErrorMessage(null, "تعذّر تحميل نشاط الوكيل.")).toBe("تعذّر تحميل نشاط الوكيل.");
    expect(panelErrorMessage({ message: "  " }, "تعذّر")).toBe("تعذّر");
    expect(panelErrorMessage("boom", "تعذّر")).toBe("تعذّر");
  });
});
