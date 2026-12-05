import type { TaskOut } from "@/types";

/** Client-side limit; align with the backend upload limit when evidence uploads exist. */
export const MAX_EVIDENCE_BYTES = 10 * 1024 * 1024;

export type EvidenceError = "type" | "size";

/** Accept images and PDFs up to MAX_EVIDENCE_BYTES (the `accept` attribute is only a hint). */
export function validateEvidence(file: Pick<File, "type" | "size">): EvidenceError | null {
  if (!(file.type.startsWith("image/") || file.type === "application/pdf")) return "type";
  if (file.size > MAX_EVIDENCE_BYTES) return "size";
  return null;
}

/** A task can be marked done when it is open/returned and has its evidence if required. */
export function canSubmitTask(task: Pick<TaskOut, "state" | "requires_evidence">, hasEvidence: boolean): boolean {
  const actionable = task.state === "open" || task.state === "returned";
  return actionable && (!task.requires_evidence || hasEvidence);
}
