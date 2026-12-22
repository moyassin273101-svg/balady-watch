import { apiFetch } from "@/lib/api";
import { apiTime, riyadhInstant } from "@/lib/datetime";
import { jsonBody } from "@/lib/human-tasks";
import { can } from "@/lib/permissions";
import { zMasarReplyIn } from "@/schemas/generated/zod.gen";
import type { CaseState, MasarReplyIn, MasarReplyOut, TaskOut } from "@/types";

/** The API's limit on the reply's text (MasarReplyIn.reply_text maxLength). */
export const MAX_REPLY_TEXT = 2000;

type ReplyTask = Pick<TaskOut, "id" | "waiting_ar">;

/**
 * May the user record Masar's reply by hand on this task? Only on the step the API marks as
 * waiting for the reply (`waiting_ar` is set exactly then: a pending reply step with an open
 * request), and only with `masar_replies:record`. The API checks both again (409 / 403).
 */
export function canRecordReply(task: ReplyTask, permissions: readonly string[] | null | undefined): boolean {
  return task.id !== null && task.waiting_ar != null && can(permissions, "masar_replies", "record");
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
