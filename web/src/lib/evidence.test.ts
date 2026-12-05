import { describe, expect, it } from "vitest";

import { canSubmitTask, MAX_EVIDENCE_BYTES, validateEvidence } from "./evidence";

describe("canSubmitTask", () => {
  it.each([
    ["open", true, false, false],
    ["open", true, true, true],
    ["open", false, false, true],
    ["returned", true, false, false],
    ["returned", true, true, true],
    ["submitted", false, true, false],
    ["completed", false, true, false],
  ] as const)("state=%s requires=%s hasEvidence=%s -> %s", (state, requires, has, expected) => {
    expect(canSubmitTask({ state, requires_evidence: requires }, has)).toBe(expected);
  });
});

describe("validateEvidence", () => {
  it("accepts images and PDFs within the limit", () => {
    expect(validateEvidence({ type: "image/png", size: 1000 })).toBeNull();
    expect(validateEvidence({ type: "application/pdf", size: MAX_EVIDENCE_BYTES })).toBeNull();
  });

  it("rejects other types and oversized files", () => {
    expect(validateEvidence({ type: "application/zip", size: 10 })).toBe("type");
    expect(validateEvidence({ type: "", size: 10 })).toBe("type");
    expect(validateEvidence({ type: "image/jpeg", size: MAX_EVIDENCE_BYTES + 1 })).toBe("size");
  });
});
