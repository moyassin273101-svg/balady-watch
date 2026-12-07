import type { MyTaskOut } from "@/types";

/** Client-side limit; align with the backend upload limit when evidence uploads exist. */
export const MAX_EVIDENCE_BYTES = 10 * 1024 * 1024;

export type EvidenceError = "type" | "size";

/** Accept images and PDFs up to MAX_EVIDENCE_BYTES (the `accept` attribute is only a hint). */
export function validateEvidence(file: Pick<File, "type" | "size">): EvidenceError | null {
  if (!(file.type.startsWith("image/") || file.type === "application/pdf")) return "type";
  if (file.size > MAX_EVIDENCE_BYTES) return "size";
  return null;
}

/** A task can be marked done when it is assigned/rejected/escalated and has evidence if required. */
export function canSubmitTask(task: Pick<MyTaskOut, "state" | "requires_evidence">, hasEvidence: boolean): boolean {
  const actionable = task.state === "assigned" || task.state === "rejected" || task.state === "escalated";
  return actionable && (!task.requires_evidence || hasEvidence);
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
