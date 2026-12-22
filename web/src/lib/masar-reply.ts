import { apiFetch } from "@/lib/api";
import { apiTime, riyadhInstant } from "@/lib/datetime";
import { jsonBody } from "@/lib/human-tasks";
import { can } from "@/lib/permissions";
import { zMasarReplyIn } from "@/schemas/generated/zod.gen";
import type { CaseState, MasarReplyIn, MasarReplyOut, TaskOut } from "@/types";

/** The API's limit on the reply's text (MasarReplyIn.reply_text maxLength). */
export const MAX_REPLY_TEXT = 2000;

type ReplyTask = Pick<TaskOut, "id" | "state" | "step_type" | "outcomes" | "waiting_ar">;

/** The reply step's outcomes in the v4 template (app/portals/adapters/balady.py). */
const REPLY_OUTCOMES = ["closure", "no_closure"];

/** Masar's reply step: the robot step whose outcomes are exactly closure / no_closure (TaskOut has no step key). */
export function isMasarReplyStep(task: Pick<TaskOut, "step_type" | "outcomes">): boolean {
  const outcomes = task.outcomes ?? [];
  return task.step_type === "robot" && outcomes.length === 2 && REPLY_OUTCOMES.every((o) => outcomes.includes(o));
}

/**
 * Does the reply step wait for Masar's reply now? Pending with `waiting_ar` (the API sets it
 * exactly then: a request is open), or escalated: the API takes a manual reply in both states
 * (app/services/masar_manual.py), and `waiting_ar` is null once the step is escalated.
 */
export function awaitsMasarReply(task: ReplyTask): boolean {
  if (task.id === null || !isMasarReplyStep(task)) return false;
  return task.state === "escalated" || (task.state === "pending" && task.waiting_ar != null);
}

/** May the user record Masar's reply by hand on this task? With `masar_replies:record`; the API checks both again (409 / 403). */
export function canRecordReply(task: ReplyTask, permissions: readonly string[] | null | undefined): boolean {
  return awaitsMasarReply(task) && can(permissions, "masar_replies", "record");
}

/** How the waiting note looks. The status is also written next to the text. */
export type WaitingTone = "normal" | "escalated";

/**
 * The waiting note's tone. The API does not send the waiting stage (alert after 3 days,
 * escalated after 7) on the task; the only signal is the case escalated while the reply
 * step waits ("needs backend" in docs/features/renewal-v4.md).
 */
export function waitingTone(caseState: CaseState | null): WaitingTone {
  return caseState === "escalated" ? "escalated" : "normal";
}

export interface ReplyForm {
  closure: "yes" | "no" | "";
  text: string;
  day: string;
  time: string;
}

export type ReplyField = "closure" | "text" | "when";
export type ReplyIssue = Partial<Record<ReplyField, string>>;

/**
 * The body to send, or the i18n key of each field's problem. The reply time is read on a
 * Riyadh clock and sent with +03:00; it cannot be in the future (the API also refuses a time
 * before the Masar request was opened, which the web does not know).
 */
export function checkReply(form: ReplyForm, now: Date): { body: MasarReplyIn } | { issues: ReplyIssue } {
  const issues: ReplyIssue = {};
  if (form.closure === "") issues.closure = "masarReply.errors.closure";
  const text = form.text.trim();
  if ([...text].length > MAX_REPLY_TEXT) issues.text = "masarReply.errors.textTooLong";
  const when = riyadhInstant(form.day, form.time);
  const at = when === null ? null : apiTime(when);
  if (when === null || at === null) issues.when = "masarReply.errors.when";
  else if (at > now.getTime()) issues.when = "masarReply.errors.future";
  if (Object.keys(issues).length > 0 || when === null) return { issues };
  const body = { closure: form.closure === "yes", reply_text: text === "" ? null : text, replied_at: when };
  const parsed = zMasarReplyIn.safeParse(body);
  return parsed.success ? { body: parsed.data } : { issues: { when: "masarReply.errors.when" } };
}

/** POST /tasks/{id}/masar-reply. `already_recorded`: the same answer was on the request. */
export async function recordMasarReply(taskId: number, body: MasarReplyIn): Promise<MasarReplyOut> {
  const { data } = await apiFetch<MasarReplyOut>(`/tasks/${taskId}/masar-reply`, jsonBody(body));
  return data;
}
