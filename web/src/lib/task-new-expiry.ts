import { addDays } from "./datetime";
import { isHandoff } from "./human-tasks";
import { taskNewExpiry } from "@/schemas/forms";
import type { TaskOut } from "@/types";

/**
 * Renewal v5, stage 11 (docs/features/renewal-v5-stages.md): its one step downloads the
 * renewed license. When that step was handed to a person, closing it by hand needs the
 * license's new expiry date: POST /tasks/{id}/complete answers 409 `proof_missing` without
 * `new_expiry_date`, and 422 when the date comes with any other task.
 */
export const LICENSE_STAGE_NO = 11;

export function needsNewExpiry(task: Pick<TaskOut, "check_result" | "stage_no">): boolean {
  return isHandoff(task) && task.stage_no === LICENSE_STAGE_NO;
}

/** The first day the API accepts: the day after today in Riyadh ("YYYY-MM-DD"). */
export function firstNewExpiryDay(today: string): string | null {
  return addDays(today, 1);
}

/**
 * What is wrong with the new expiry date (an i18n key), or null. A real calendar day by the
 * contract's schema, after `today` (Riyadh, "YYYY-MM-DD"): the API refuses today and the past.
 */
export function newExpiryIssue(value: string, today: string): string | null {
  const day = value.trim();
  if (day === "") return "tasks.newExpiryRequired";
  if (!taskNewExpiry.safeParse(day).success) return "tasks.newExpiryInvalid";
  return day > today ? null : "tasks.newExpiryPast";
}
