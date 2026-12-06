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

/** Kanban columns (approved for the web demo; backend to publish in DESIGN.md §9 / OpenAPI). */
export type CaseState =
  | "open"
  | "in_progress"
  | "waiting_human"
  | "escalated"
  | "closed"
  | "cancelled";

/**
 * Task lifecycle used by the web demo (backend to publish these values in
 * DESIGN.md §9 / OpenAPI): assigned -> submitted ("done" pressed) ->
 * checking (agent_check) -> done, or rejected back to the assignee with a reason
 * (escalated after repeated rejections). Escalated tasks stay actionable by a
 * manager. `upcoming` lives only in CaseStepState.
 */
export type TaskState =
  | "pending"
  | "assigned"
  | "submitted"
  | "checking"
  | "done"
  | "rejected"
  | "escalated"
  | "cancelled"
  | "skipped";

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

/**
 * Demo-only shapes for the case detail screen. The backend does not publish these
 * endpoints yet (planned: GET /cases/{id}, GET /cases/{id}/events/stream); keep them
 * separate from the contract so they are easy to replace with generated types.
 */

export type AgentDecision = "approved" | "rejected" | "retry" | "info";

/** One line in the live "Agent activity" panel. */
export interface CaseEvent {
  id: string;
  /** ISO date-time. */
  at: string;
  /** Short tool/actor label, e.g. "Playwright · بوابة بلدي". */
  tool: string;
  /** Short Arabic reasoning summary. */
  summary: string;
  decision: AgentDecision;
  /** 0..1 confidence for the decision. */
  confidence: number;
}

export type CaseStepState = "done" | "current" | "pending" | "skipped" | "upcoming";

/** A step row in the case timeline. `upcoming` marks the next step, not a live task state. */
export interface CaseStepView {
  seq: number;
  name: string;
  type: StepType;
  state: CaseStepState;
  assignee: string | null;
  /** ISO date-time for finished steps. */
  at: string | null;
}

export type RobotStepStatus = "success" | "running" | "failed" | "queued";

export interface RobotStep {
  seq: number;
  name: string;
  status: RobotStepStatus;
  /** Mock screenshot caption/thumbnail label; null when no screenshot exists yet. */
  screenshot: string | null;
}

export interface RobotRun {
  id: number;
  robot: string;
  status: "running" | "done" | "failed";
  steps: RobotStep[];
}
