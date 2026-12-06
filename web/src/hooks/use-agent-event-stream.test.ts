import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { eventId } from "./use-agent-event-stream";

describe("eventId - crypto.randomUUID fallback", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("uses crypto.randomUUID when available", () => {
    const id = eventId(1, 1);
    expect(id).toMatch(/^1-live-1-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/);
  });

  it("falls back to timestamp-random when crypto is unavailable", () => {
    vi.stubGlobal("crypto", undefined as unknown as typeof crypto);
    const id = eventId(1, 1);
    expect(id).toMatch(/^1-live-1-[0-9a-z]{8}-[0-9a-z]{8}$/);
  });

  it("falls back when crypto.randomUUID is not a function", () => {
    vi.stubGlobal("crypto", { randomUUID: "not-a-function" } as unknown as typeof crypto);
    const id = eventId(1, 1);
    expect(id).toMatch(/^1-live-1-[0-9a-z]{8}-[0-9a-z]{8}$/);
  });

  it("generates unique IDs across multiple calls with fallback", () => {
    vi.stubGlobal("crypto", undefined as unknown as typeof crypto);
    const ids = new Set<string>();
    for (let i = 0; i < 20; i++) {
      ids.add(eventId(1, i + 1));
    }
    expect(ids.size).toBe(20);
  });

  it("works with fallback when crypto is not available", () => {
    vi.stubGlobal("crypto", undefined as unknown as typeof crypto);
    const id = eventId(42, 5);
    expect(id).toMatch(/^42-live-5-[0-9a-z]{8}-[0-9a-z]{8}$/);
  });
});