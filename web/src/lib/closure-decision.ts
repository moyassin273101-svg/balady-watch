import { apiFetch } from "@/lib/api";
import { jsonBody } from "@/lib/human-tasks";
import { zClosureDecisionIn } from "@/schemas/generated/zod.gen";
import type { BranchOut, ClosureDecisionIn, TaskOut } from "@/types";

/** The API's limit on the cancel reason (ClosureDecisionIn.reason maxLength). */
export const MAX_CANCEL_REASON = 2000;

/** The closure decision step's own outcomes (app/portals/adapters/balady.py, v4). */
export const CLOSURE_OUTCOMES = ["transfer", "cancel"] as const;

type DecisionTask = Pick<TaskOut, "step_type" | "outcomes" | "state">;

/**
 * Is this the closure decision task? A person's step whose outcomes are exactly transfer and
 * cancel. «تم» is not offered on it: the API answers 409 there, it has its own action.
 */
export function isClosureDecision(task: Pick<TaskOut, "step_type" | "outcomes">): boolean {
  const outcomes = task.outcomes ?? [];
  return task.step_type === "human" && outcomes.length === 2 && CLOSURE_OUTCOMES.every((o) => outcomes.includes(o));
}

/** Does the closure decision wait now (the API's states: assigned or escalated)? */
export function awaitsClosureDecision(task: DecisionTask): boolean {
  return isClosureDecision(task) && (task.state === "assigned" || task.state === "escalated");
}

/**
 * The branches the license may move to: the user's active branches (GET /branches lists only
 * active ones in scope) without the license's current branch. The API checks scope (404),
 * activity and an existing license of the same kind (409) again.
 */
export function transferTargets(branches: readonly BranchOut[], currentCode: string): BranchOut[] {
  return branches.filter((branch) => branch.code !== currentCode);
}

/**
 * The picked branch while it is still offered. A refresh of the branch list can drop it while
 * the dialog is open; then nothing is picked, and the submit asks for a branch again.
 */
export function chosenTarget(targets: readonly BranchOut[], targetId: number | null): BranchOut | null {
  return targets.find((branch) => branch.id === targetId) ?? null;
}

export type DecisionForm = { decision: "transfer"; targetId: number | null } | { decision: "cancel"; reason: string };

/** The body to send, or the i18n key of the problem. */
export function checkDecision(form: DecisionForm): { body: ClosureDecisionIn } | { issue: string } {
  if (form.decision === "transfer") {
    if (form.targetId === null) return { issue: "closureDecision.errors.target" };
    const parsed = zClosureDecisionIn.safeParse({ decision: "transfer", target_branch_id: form.targetId });
    return parsed.success ? { body: parsed.data } : { issue: "closureDecision.errors.target" };
  }
  const reason = form.reason.trim();
  if (reason === "") return { issue: "closureDecision.errors.reasonRequired" };
  if ([...reason].length > MAX_CANCEL_REASON) return { issue: "closureDecision.errors.reasonTooLong" };
  const parsed = zClosureDecisionIn.safeParse({ decision: "cancel", reason });
  return parsed.success ? { body: parsed.data } : { issue: "closureDecision.errors.reasonTooLong" };
}

/** POST /tasks/{id}/closure-decision: the license moves or is cancelled, and the case closes. */
export async function takeClosureDecision(taskId: number, body: ClosureDecisionIn): Promise<TaskOut> {
  const { data } = await apiFetch<TaskOut>(`/tasks/${taskId}/closure-decision`, jsonBody(body));
  return data;
}
