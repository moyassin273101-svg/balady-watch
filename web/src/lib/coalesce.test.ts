import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { coalesce } from "./coalesce";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("coalesce", () => {
  it("runs once after a burst", () => {
    const fn = vi.fn();
    const { call } = coalesce(fn, 300);
    for (let i = 0; i < 20; i++) call();
    vi.advanceTimersByTime(299);
    expect(fn).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(fn).toHaveBeenCalledOnce();
  });

  it("runs again for a later burst", () => {
    const fn = vi.fn();
    const { call } = coalesce(fn, 300);
    call();
    vi.advanceTimersByTime(300);
    call();
    vi.advanceTimersByTime(300);
    expect(fn).toHaveBeenCalledTimes(2);
  });

  it("drops a pending call on cancel", () => {
    const fn = vi.fn();
    const { call, cancel } = coalesce(fn, 300);
    call();
    cancel();
    vi.advanceTimersByTime(1000);
    expect(fn).not.toHaveBeenCalled();
  });
});
