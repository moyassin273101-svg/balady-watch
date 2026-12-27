"use client";

import { ApiError, apiFetch, INVALID_INPUT_MESSAGE } from "./api";
import { can } from "./permissions";
import { firstIssue } from "./validation";
import {
  evidenceUpload,
  MAX_NOTE_LENGTH,
  taskApproveForm,
  taskCompleteForm,
  taskHandoffForm,
  taskRejectForm,
} from "@/schemas/forms";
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
  return task.state === "escalated" && can(me.permissions, "tasks", "complete_escalated");
}

/** The case's task the signed-in user can act on now (case page), if any. */
export function myOpenTask(timeline: TaskOut[], me: Pick<MeOut, "id" | "permissions">): TaskOut | null {
  return (
    timeline.find((task) => task.id !== null && taskActionKind(task) !== null && isMyTask(task, me)) ?? null
  );
}

export { MAX_NOTE_LENGTH };

/**
 * Evidence on a task's form: "none" (the step needs none, or it is an approval), "pick"
 * (the file picker), or "no_permission": the step needs evidence but the user's roles do
 * not hold `documents:create`, so POST /documents would answer 403. The form then says who
 * must attach it instead of offering a picker that cannot work.
 */
export type EvidenceMode = "none" | "pick" | "no_permission";

export function evidenceMode(
  kind: TaskActionKind,
  requiresEvidence: boolean,
  permissions: readonly string[] | null | undefined,
): EvidenceMode {
  if (kind === "decide" || !requiresEvidence) return "none";
  return can(permissions, "documents", "create") ? "pick" : "no_permission";
}

export interface SubmitInput {
  kind: TaskActionKind;
  requiresEvidence: boolean;
  hasEvidence: boolean;
  note: string;
  /** False when the user may not upload (`evidenceMode` "no_permission"). Default: may. */
  canUpload?: boolean;
}

/** Why the submit button stays disabled (an i18n key), or null when it can be pressed. */
export function blockReason(input: SubmitInput, decision?: "approve" | "reject"): string | null {
  const note = input.note.trim();
  if (note.length > MAX_NOTE_LENGTH) return "tasks.noteTooLong";
  if (input.kind === "decide") return noteIssue(input, decision);
  if (input.requiresEvidence && !input.hasEvidence) {
    return input.canUpload === false ? "tasks.evidenceNoPermission" : "tasks.evidenceFirst";
  }
  return noteIssue(input);
}

/** What is wrong with the note for this action (an i18n key), by the form's Zod schema. */
export function noteIssue(input: Pick<SubmitInput, "kind" | "note">, decision?: "approve" | "reject"): string | null {
  const note = input.note.trim();
  if (input.kind === "decide") {
    const form = decision === "reject" ? taskRejectForm : taskApproveForm;
    const issue = firstIssue(form.safeParse({ decision: decision ?? "approve", note: note === "" && decision !== "reject" ? null : note }));
    return issue ? (issue.key === "validation.tooLong" ? "tasks.noteTooLong" : issue.key) : null;
  }
  const form = input.kind === "handoff" ? taskHandoffForm : taskCompleteForm;
  const issue = firstIssue(form.safeParse({ note: note === "" && input.kind !== "handoff" ? null : note }));
  return issue ? (issue.key === "validation.tooLong" ? "tasks.noteTooLong" : issue.key) : null;
}

export function jsonBody(body: unknown): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

/** POST /documents: the evidence file of a case (PDF/JPEG/PNG/WEBP, 10 MB, checked again by the API). */
export async function uploadEvidence(caseId: number, file: File): Promise<DocumentOut> {
  const fields = evidenceUpload.safeParse({ case_id: caseId, kind: "evidence" });
  if (!fields.success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  const form = new FormData();
  form.append("file", file);
  form.append("case_id", String(fields.data.case_id));
  form.append("kind", fields.data.kind);
  const { data } = await apiFetch<DocumentOut>("/documents", { method: "POST", body: form });
  return data;
}

/**
 * POST /tasks/{id}/complete ("تم التنفيذ", or closing a hand-off with its reason).
 * `newExpiry` ("YYYY-MM-DD") goes only with a handed-off license download (lib/task-new-expiry.ts):
 * the API refuses the field on any other task, so it is left out when not given.
 */
export async function completeTask(
  taskId: number,
  note: string,
  evidenceFileId: number | null,
  newExpiry: string | null = null,
): Promise<TaskOut> {
  const body = {
    note: note.trim() === "" ? null : note.trim(),
    evidence_file_id: evidenceFileId,
    ...(newExpiry ? { new_expiry_date: newExpiry } : {}),
  };
  const { data } = await apiFetch<TaskOut>(`/tasks/${taskId}/complete`, jsonBody(body));
  return data;
}

/** POST /tasks/{id}/decide: approve, or reject with the reason. */
export async function decideTask(taskId: number, decision: "approve" | "reject", note: string): Promise<TaskOut> {
  const body = { decision, note: note.trim() === "" ? null : note.trim() };
  const { data } = await apiFetch<TaskOut>(`/tasks/${taskId}/decide`, jsonBody(body));
  return data;
}
