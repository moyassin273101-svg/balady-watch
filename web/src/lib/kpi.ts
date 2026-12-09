import { apiTime } from "@/lib/datetime";
import type { StatusTone } from "@/lib/status";
import type { CaseState, TaskState } from "@/types";

/** DESIGN.md §1 — a renewal starts when the asset has 90 days or fewer left. */
export const RENEWAL_WINDOW_DAYS = 90;

export function isInRenewalWindow(asset: { days_left: number }): boolean {
  return asset.days_left <= RENEWAL_WINDOW_DAYS;
}

export function countInRenewalWindow(assets: { days_left: number }[]): number {
  return assets.filter(isInRenewalWindow).length;
}

const ACTIVE_CASE_STATES: readonly CaseState[] = ["open", "in_progress", "waiting_human", "escalated"];

export function isActiveCase(c: { state: CaseState }): boolean {
  return ACTIVE_CASE_STATES.includes(c.state);
}

export function countActiveCases(cases: { state: CaseState }[]): number {
  return cases.filter(isActiveCase).length;
}

const OVERDUE_TASK_STATES: readonly TaskState[] = ["assigned", "rejected", "escalated"];

export function isOverdueTask(task: { due_at: string; state: TaskState }, now: Date): boolean {
  const due = apiTime(task.due_at);
  return OVERDUE_TASK_STATES.includes(task.state) && due !== null && due < now.getTime();
}

export function countOverdueTasks(tasks: { due_at: string; state: TaskState }[], now: Date): number {
  return tasks.filter((task) => isOverdueTask(task, now)).length;
}

export function isWaitingOnHuman(task: { state: TaskState }): boolean {
  return task.state === "assigned" || task.state === "rejected" || task.state === "escalated";
}

export function countWaitingOnHumans(tasks: { state: TaskState }[]): number {
  return tasks.filter(isWaitingOnHuman).length;
}

/** Confidence bar tone: >= 0.9 healthy, >= 0.7 caution, below that risky. */
export function confidenceTone(confidence: number): StatusTone {
  if (confidence >= 0.9) return "ok";
  if (confidence >= 0.7) return "warning";
  return "danger";
}
