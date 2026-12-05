/**
 * PROVISIONAL types for cases and tasks.
 *
 * The API contract (../openapi.json) has no case/task endpoints yet (planned for P2).
 * These shapes follow docs/DESIGN.md §2, §4 and §9 and are used by mock data only.
 * Replace them with generated types from `api.d.ts` once the backend publishes
 * the endpoints; do not build API calls on top of them.
 */

/** DESIGN.md §2 — the four step types. */
export type StepType = "robot" | "human" | "approval" | "agent_check";

/** DESIGN.md §4 — platform roles. */
export type Role =
  | "admin"
  | "licensing_manager"
  | "regional_manager"
  | "finance_approver"
  | "accountant"
  | "branch_officer"
  | "procurement"
  | "viewer";

/** Mirrors the backend LICENSE_TYPES (assets.kind in v2). */
export type AssetKind =
  | "balady"
  | "civil_defense"
  | "commercial_register"
  | "signboard"
  | "maintenance_contract"
  | "cleaning_contract"
  | "other";

/** Kanban columns. Not defined in DESIGN.md yet: to be confirmed by the backend. */
export type CaseState =
  | "new"
  | "in_progress"
  | "waiting_human"
  | "verifying"
  | "escalated"
  | "closed";

/**
 * Human-task lifecycle (DESIGN.md §2): open -> submitted ("done" pressed) ->
 * agent_check -> completed, or returned to the assignee with a reason.
 */
export type TaskState = "open" | "returned" | "submitted" | "completed";

export interface CaseOut {
  id: number;
  /** Display number, e.g. "BW-CASE-000123" (DESIGN.md §5). */
  number: string;
  asset_id: number;
  asset_kind: AssetKind;
  asset_number: string | null;
  branch_code: string;
  branch_name: string;
  template_kind: string;
  state: CaseState;
  current_step_name: string | null;
  current_step_type: StepType | null;
  assignee_name: string | null;
  /** ISO date of the asset expiry. */
  expiry_date: string;
  days_left: number;
  /** ISO date-time. */
  opened_at: string;
  closed_at: string | null;
}

export interface TaskOut {
  id: number;
  case_id: number;
  case_number: string;
  branch_code: string;
  branch_name: string;
  asset_kind: AssetKind;
  step_name: string;
  step_type: StepType;
  assignee_name: string;
  state: TaskState;
  /** ISO date-time when the task opened; SLA progress runs from here to due_at. */
  opened_at: string;
  /** ISO date-time. */
  due_at: string;
  sla_hours: number;
  requires_evidence: boolean;
  /** How many times agent_check returned the task (escalates after 2). */
  attempts: number;
  return_reason: string | null;
  /** Mock only: name of the attached proof until uploads (evidence_file_id) exist. */
  evidence_name?: string | null;
  expiry_date: string;
  days_left: number;
}

export interface CurrentUser {
  name: string;
  email: string;
  roles: Role[];
}
