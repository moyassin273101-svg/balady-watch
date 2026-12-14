"use client";

import { ApiError, apiFetch, INVALID_INPUT_MESSAGE } from "./api";
import type { CaseTriggerOut, CaseTriggerPatch, TriggerRobotOut, TriggerTemplateOut } from "@/types";

/**
 * The admin screen «ربط الروبوتات بحالات الرخص» (docs/features/case-triggers.md): which case
 * template and which robot a license situation (expiring, suspended, cancelled) starts.
 * The API offers each row's allowed templates and its active, compatible robots; the screen
 * only chooses among them, and the API checks every change again.
 */

export const TRIGGERS_PAGE = "/admin/case-triggers";
export const ROBOT_REGISTRY_PAGE = "/admin/robots";

/** What a row's controls hold before saving. */
export interface TriggerDraft {
  template_key: string;
  robot_definition_id: number | null;
  enabled: boolean;
}

export function draftOf(row: CaseTriggerOut): TriggerDraft {
  return { template_key: row.template_key, robot_definition_id: row.robot_definition_id, enabled: row.enabled };
}

export function templateOf(row: CaseTriggerOut, key: string): TriggerTemplateOut | null {
  return row.templates.find((template) => template.key === key) ?? null;
}

/** A template with no robot step (renewal) takes its robots from the robot registry. */
export function takesRobot(row: CaseTriggerOut, key: string): boolean {
  return templateOf(row, key)?.robot_step_key != null;
}

/** The robots the API offers for this row that serve the chosen template. */
export function robotsFor(row: CaseTriggerOut, key: string): TriggerRobotOut[] {
  return takesRobot(row, key) ? row.robots.filter((robot) => robot.template_key === key) : [];
}

/**
 * Choosing another template drops a robot that does not serve it (the API does the same);
 * going back to the saved template brings its saved robot back.
 */
export function withTemplate(row: CaseTriggerOut, draft: TriggerDraft, key: string): TriggerDraft {
  if (key === row.template_key && draft.template_key !== key) return { ...draft, template_key: key, robot_definition_id: row.robot_definition_id };
  const kept = robotsFor(row, key).some((robot) => robot.id === draft.robot_definition_id);
  return { ...draft, template_key: key, robot_definition_id: kept ? draft.robot_definition_id : null };
}

/**
 * Only the fields that differ from the saved row, or null when nothing changed. With a new
 * template the robot is always sent: the API clears it when it is left out.
 */
export function changesOf(row: CaseTriggerOut, draft: TriggerDraft): CaseTriggerPatch | null {
  const patch: CaseTriggerPatch = {};
  const newTemplate = draft.template_key !== row.template_key;
  if (newTemplate) patch.template_key = draft.template_key;
  if (draft.robot_definition_id !== row.robot_definition_id || (newTemplate && draft.robot_definition_id !== null)) {
    patch.robot_definition_id = draft.robot_definition_id;
  }
  if (draft.enabled !== row.enabled) patch.enabled = draft.enabled;
  return Object.keys(patch).length > 0 ? patch : null;
}

/** A draft the API would refuse: a template or robot that is not among the row's offers. */
export function draftIssue(row: CaseTriggerOut, draft: TriggerDraft): string | null {
  if (!templateOf(row, draft.template_key)) return "caseTriggers.templateNotOffered";
  const robot = draft.robot_definition_id;
  if (robot === null || (robot === row.robot_definition_id && draft.template_key === row.template_key)) return null;
  return robotsFor(row, draft.template_key).some((offer) => offer.id === robot) ? null : "caseTriggers.robotNotOffered";
}

export type ChangeField = "template" | "robot" | "enabled";
export interface ChangeLine {
  field: ChangeField;
  before: string;
  after: string;
}
export interface ChangeLabels {
  noRobot: string;
  robotOff: string;
  on: string;
  off: string;
}

function robotName(row: CaseTriggerOut, id: number | null, labels: ChangeLabels): string {
  if (id === null) return labels.noRobot;
  // A linked robot the API no longer offers was disabled in the registry.
  return row.robots.find((robot) => robot.id === id)?.display_name_ar ?? labels.robotOff;
}

/** Before and after of every field the save would change: what the confirmation shows. */
export function changeLines(row: CaseTriggerOut, draft: TriggerDraft, labels: ChangeLabels): ChangeLine[] {
  const lines: ChangeLine[] = [];
  const name = (key: string): string => templateOf(row, key)?.name_ar ?? key;
  if (draft.template_key !== row.template_key) {
    lines.push({ field: "template", before: name(row.template_key), after: name(draft.template_key) });
  }
  if (draft.robot_definition_id !== row.robot_definition_id) {
    lines.push({ field: "robot", before: robotName(row, row.robot_definition_id, labels), after: robotName(row, draft.robot_definition_id, labels) });
  }
  if (draft.enabled !== row.enabled) {
    lines.push({ field: "enabled", before: row.enabled ? labels.on : labels.off, after: draft.enabled ? labels.on : labels.off });
  }
  return lines;
}

/** GET /admin/case-triggers: one row per license kind and situation that has a template. */
export async function listCaseTriggers(): Promise<CaseTriggerOut[]> {
  return (await apiFetch<CaseTriggerOut[]>("/admin/case-triggers")).data;
}

/** PATCH /admin/case-triggers/{id} with the changed fields only; nothing is sent for an invalid draft. */
export async function saveCaseTrigger(row: CaseTriggerOut, draft: TriggerDraft): Promise<CaseTriggerOut> {
  const patch = changesOf(row, draft);
  if (!patch || draftIssue(row, draft)) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  return (await apiFetch<CaseTriggerOut>(`/admin/case-triggers/${row.id}`, {
    method: "PATCH", body: JSON.stringify(patch), headers: { "Content-Type": "application/json" },
  })).data;
}
