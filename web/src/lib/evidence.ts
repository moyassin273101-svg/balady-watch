import { EVIDENCE_TYPES, evidenceFile, MAX_EVIDENCE_BYTES } from "@/schemas/forms";

/** Same limit and types as POST /documents: schemas/forms.ts (the API checks the content too). */
export { EVIDENCE_TYPES, MAX_EVIDENCE_BYTES };
/** The file input's `accept` attribute (a hint only; validateEvidence decides). */
export const EVIDENCE_ACCEPT = EVIDENCE_TYPES.join(",");

export type EvidenceError = "type" | "size";

/** Accept PDF/JPEG/PNG/WEBP up to MAX_EVIDENCE_BYTES (the `accept` attribute is only a hint). */
export function validateEvidence(file: Pick<File, "type" | "size">): EvidenceError | null {
  const parsed = evidenceFile.safeParse({ type: file.type, size: file.size });
  if (parsed.success) return null;
  return parsed.error.issues.some((issue) => issue.path[0] === "type") ? "type" : "size";
}

/**
 * Read the picked file and clear the input, so choosing the same file again still fires
 * `change` and the file is re-checked (e.g. after it was rejected).
 */
export function takePickedFile(input: { files: ArrayLike<File> | null; value: string }): File | null {
  const file = input.files && input.files.length > 0 ? input.files[0] : null;
  input.value = "";
  return file;
}
