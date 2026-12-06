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

  const fallbackCases = [
    { desc: "crypto undefined", crypto: undefined as unknown as typeof crypto },
    { desc: "crypto.randomUUID not a function", crypto: { randomUUID: "not-a-function" } as unknown as typeof crypto },
  ];

  for (const { desc, crypto } of fallbackCases) {
    it(`falls back to timestamp-random when ${desc}`, () => {
      vi.stubGlobal("crypto", crypto);
      const id = eventId(1, 1);
      expect(id).toMatch(/^1-live-1-[0-9a-z]{1,8}-[0-9a-z]{1,8}$/);
    });
  }

  it("generates unique IDs across multiple calls with same arguments", () => {
    vi.stubGlobal("crypto", undefined as unknown as typeof crypto);
    const ids = new Set<string>();
    for (let i = 0; i < 20; i++) {
      ids.add(eventId(1, 1));
    }
    expect(ids.size).toBe(20);
  });
});