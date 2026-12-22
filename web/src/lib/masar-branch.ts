import { ApiError, apiFetch } from "@/lib/api";
import { jsonBody } from "@/lib/human-tasks";
import type { MasarCandidate, TaskOut } from "@/types";

/** The API's limit on the confirmed name, after trimming (app/services/masar_branch.py MAX_NAME). */
export const MAX_MASAR_BRANCH_NAME = 200;

type WaitingTask = Pick<TaskOut, "waiting_for" | "masar_request_open">;

/**
 * Does the API say this task waits for the Masar branch name? `waiting_for` says so
 * (the robot was unsure of the name); once a Masar request is open for the case
 * (`masar_request_open`) the name can no longer change, so the action is not offered.
 */
export function awaitsMasarBranch(task: WaitingTask): boolean {
  return task.waiting_for === "masar_branch" && task.masar_request_open !== true;
}

/** The robot's candidates, best score first; none when the API sent none. */
export function branchCandidates(task: Pick<TaskOut, "masar_branch_candidates">): MasarCandidate[] {
  return [...(task.masar_branch_candidates ?? [])].sort((a, b) => b.score - a.score);
}

/** A candidate's score as a whole percent (scores are 0..1). */
export function scorePercent(score: number): number {
  return Math.round(Math.min(Math.max(score, 0), 1) * 100);
}

export type BranchNameError = "masarBranch.errors.required" | "masarBranch.errors.tooLong";

/**
 * The name as the API stores it (trimmed, inner spaces collapsed), or why it cannot be sent.
 * The length is counted in characters (code points), as the API's Python `len` counts them.
 */
export function checkBranchName(raw: string): { name: string } | { error: BranchNameError } {
  const name = raw.split(/\s+/).filter(Boolean).join(" ");
  if (name === "") return { error: "masarBranch.errors.required" };
  if ([...name].length > MAX_MASAR_BRANCH_NAME) return { error: "masarBranch.errors.tooLong" };
  return { name };
}

/** POST /tasks/{id}/masar-branch: the task goes back to the Masar robot. */
export async function confirmMasarBranch(taskId: number, name: string): Promise<TaskOut> {
  const { data } = await apiFetch<TaskOut>(`/tasks/${taskId}/masar-branch`, jsonBody({ masar_branch_name: name }));
  return data;
}

/**
 * The message for a refused confirmation: the API's Arabic detail for 404 (out of scope),
 * 403 (not the caller's task), 409 (no longer waiting for a name) and 422 (bad name); a
 * generic message otherwise (a network failure, an empty detail).
 */
export function confirmErrorMessage(cause: unknown, generic: string): string {
  if (cause instanceof ApiError && [403, 404, 409, 422].includes(cause.status) && cause.message) {
    return cause.message;
  }
  return generic;
}
