import { describe, expect, it } from "vitest";

import { canSubmitTask, MAX_EVIDENCE_BYTES, takePickedFile, validateEvidence } from "./evidence";

describe("canSubmitTask", () => {
  it.each([
    ["assigned", true, false, false],
    ["assigned", true, true, true],
    ["assigned", false, false, true],
    ["rejected", true, false, false],
    ["rejected", true, true, true],
    ["rejected", false, false, true],
    ["escalated", true, false, false],
    ["escalated", true, true, true],
    ["escalated", false, false, true],
    ["pending", false, true, false],
    ["submitted", false, true, false],
    ["checking", false, true, false],
    ["done", false, true, false],
    ["cancelled", false, true, false],
    ["skipped", false, true, false],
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

describe("takePickedFile", () => {
  it("returns the file and clears the input so the same file can be picked again", () => {
    const file = { name: "receipt.zip" } as File;
    const input = { files: [file], value: String.raw`C:\fakepath\receipt.zip` };
    expect(takePickedFile(input)).toBe(file);
    expect(input.value).toBe("");
    // A second pick of the same file yields it again and clears again.
    input.value = String.raw`C:\fakepath\receipt.zip`;
    expect(takePickedFile(input)).toBe(file);
    expect(input.value).toBe("");
  });

  it("returns null when the dialog is cancelled", () => {
    const input = { files: [] as File[], value: "" };
    expect(takePickedFile(input)).toBeNull();
  });
});
