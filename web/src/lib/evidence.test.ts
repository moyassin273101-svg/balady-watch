import { describe, expect, it } from "vitest";

import { MAX_EVIDENCE_BYTES, takePickedFile, validateEvidence } from "./evidence";

describe("validateEvidence", () => {
  it("accepts images and PDFs within the limit", () => {
    expect(validateEvidence({ type: "image/png", size: 1000 })).toBeNull();
    expect(validateEvidence({ type: "application/pdf", size: MAX_EVIDENCE_BYTES })).toBeNull();
  });

  it("rejects other types and oversized files", () => {
    expect(validateEvidence({ type: "application/zip", size: 10 })).toBe("type");
    expect(validateEvidence({ type: "", size: 10 })).toBe("type");
    expect(validateEvidence({ type: "image/gif", size: 10 })).toBe("type");
    expect(validateEvidence({ type: "image/webp", size: 10 })).toBeNull();
    expect(validateEvidence({ type: "image/jpeg", size: MAX_EVIDENCE_BYTES + 1 })).toBe("size");
    expect(MAX_EVIDENCE_BYTES).toBe(10 * 1024 * 1024);
    expect(validateEvidence({ type: "application/pdf", size: 11 * 1024 * 1024 })).toBe("size");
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
