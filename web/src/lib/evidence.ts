/** Same limit and types as POST /documents (app/services/documents.py checks the content too). */
export const MAX_EVIDENCE_BYTES = 10 * 1024 * 1024;
export const EVIDENCE_TYPES: readonly string[] = ["application/pdf", "image/jpeg", "image/png", "image/webp"];
/** The file input's `accept` attribute (a hint only; validateEvidence decides). */
export const EVIDENCE_ACCEPT = EVIDENCE_TYPES.join(",");

export type EvidenceError = "type" | "size";

/** Accept PDF/JPEG/PNG/WEBP up to MAX_EVIDENCE_BYTES (the `accept` attribute is only a hint). */
export function validateEvidence(file: Pick<File, "type" | "size">): EvidenceError | null {
  if (!EVIDENCE_TYPES.includes(file.type)) return "type";
  if (file.size > MAX_EVIDENCE_BYTES) return "size";
  return null;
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
