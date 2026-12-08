"use client";

import { apiFetch } from "./api";
import type { DocumentOut, MeOut, TaskOut } from "@/types";

/**
 * What a person can do with a task (docs/API_CONTRACT_P2.md, human tasks):
 * - "complete": a `human` step → POST /tasks/{id}/complete ("تم التنفيذ"), note optional;
 * - "handoff": a task the agent (or the robot guard, the SLA, a rejected approval) handed to
 *   a person → the same endpoint, the note (the decision's reason) is mandatory;
 * - "decide": an `approval` step → POST /tasks/{id}/decide (approve / reject with a reason).
 */
export type TaskActionKind = "complete" | "handoff" | "decide";

type ActionTask = Pick<TaskOut, "state" | "step_type" | "check_result">;

const OPEN_STATES: readonly TaskOut["state"][] = ["assigned", "rejected", "escalated"];
const HANDOFF_STATES: readonly TaskOut["state"][] = ["assigned", "escalated"];

export function isHandoff(task: Pick<TaskOut, "check_result">): boolean {
  return task.check_result?.handoff === true;
}

/** The action the task waits for, or null when a person has nothing to do on it now. */
export function taskActionKind(task: ActionTask): TaskActionKind | null {
  if (isHandoff(task)) return HANDOFF_STATES.includes(task.state) ? "handoff" : null;
  if (task.step_type === "approval") return HANDOFF_STATES.includes(task.state) ? "decide" : null;
  if (task.step_type === "human") return OPEN_STATES.includes(task.state) ? "complete" : null;
  return null;
}

/** Is the signed-in user the one who acts on this task? The API still checks (403). */
export function isMyTask(task: Pick<TaskOut, "state" | "assignee">, me: Pick<MeOut, "id" | "permissions">): boolean {
  if (task.assignee?.id === me.id) return true;
  return task.state === "escalated" && me.permissions.includes("tasks:complete_escalated");
}

/** The case's task the signed-in user can act on now (case page), if any. */
export function myOpenTask(timeline: TaskOut[], me: Pick<MeOut, "id" | "permissions">): TaskOut | null {
  return (
    timeline.find((task) => task.id !== null && taskActionKind(task) !== null && isMyTask(task, me)) ?? null
  );
}

export const MAX_NOTE_LENGTH = 2000;

export interface SubmitInput {
  kind: TaskActionKind;
  requiresEvidence: boolean;
  hasEvidence: boolean;
  note: string;
}

/** Why the submit button stays disabled (an i18n key), or null when it can be pressed. */
export function blockReason(input: SubmitInput, decision?: "approve" | "reject"): string | null {
  const note = input.note.trim();
  if (note.length > MAX_NOTE_LENGTH) return "tasks.noteTooLong";
  if (input.kind === "decide") return decision === "reject" && note === "" ? "tasks.rejectReasonRequired" : null;
  if (input.requiresEvidence && !input.hasEvidence) return "tasks.evidenceFirst";
  if (input.kind === "handoff" && note === "") return "tasks.handoffReasonRequired";
  return null;
}

/**
 * DESIGN §5 SLA stage from the server's `sla_ratio`. TEMPORARY: a copy of the limits in
 * app/services/sla.py (STAGES: 0.5 / 1.0 / 1.5), because MyTaskOut has no `sla_stage` yet.
 * Remove this and read `task.sla_stage` as soon as the backend adds the field (requested in
 * PR #33, "Requests to other owners"); the copy can drift from the server until then.
 */
export type SlaStage = 0 | 1 | 2 | 3;

export function slaStage(ratio: number | null): SlaStage {
  if (ratio === null) return 0;
  if (ratio >= 1.5) return 3;
  if (ratio >= 1) return 2;
  if (ratio >= 0.5) return 1;
  return 0;
}

export function jsonBody(body: unknown): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

/** POST /documents: the evidence file of a case (PDF/JPEG/PNG/WEBP, 10 MB, checked again by the API). */
export async function uploadEvidence(caseId: number, file: File): Promise<DocumentOut> {
  const form = new FormData();
  form.append("file", file);
  form.append("case_id", String(caseId));
  form.append("kind", "evidence");
  const { data } = await apiFetch<DocumentOut>("/documents", { method: "POST", body: form });
  return data;
}

/** POST /tasks/{id}/complete ("تم التنفيذ", or closing a hand-off with its reason). */
export async function completeTask(taskId: number, note: string, evidenceFileId: number | null): Promise<TaskOut> {
  const body = { note: note.trim() === "" ? null : note.trim(), evidence_file_id: evidenceFileId };
  const { data } = await apiFetch<TaskOut>(`/tasks/${taskId}/complete`, jsonBody(body));
  return data;
}

/** POST /tasks/{id}/decide: approve, or reject with the reason. */
export async function decideTask(taskId: number, decision: "approve" | "reject", note: string): Promise<TaskOut> {
  const body = { decision, note: note.trim() === "" ? null : note.trim() };
  const { data } = await apiFetch<TaskOut>(`/tasks/${taskId}/decide`, jsonBody(body));
  return data;
}
