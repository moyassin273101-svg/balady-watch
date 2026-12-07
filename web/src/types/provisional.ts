/**
 * Demo-only types for the screens that still run on mock data:
 * the agent activity panel, the robot panel and "my tasks".
 *
 * Contract-backed shapes now come from `api.d.ts` (see `./index.ts`); do not add
 * API types here. These exist only so the mock panels can render until the backend
 * publishes their endpoints (agent steps, robot runs, GET /me/tasks).
 */

/** DESIGN.md §2 — the four step types. */
export type StepType = "robot" | "human" | "approval" | "agent_check";

/** Mirrors assets.kind; keeps the demo kinds the backend adds later. */
export type AssetKind =
  | "balady"
  | "civil_defense"
  | "commercial_register"
  | "signboard"
  | "maintenance_contract"
  | "cleaning_contract"
  | "other";

/** Kanban columns (published by the API as CaseState). */
export type CaseState =
  | "open"
  | "in_progress"
  | "waiting_human"
  | "escalated"
  | "closed"
  | "cancelled";

/** Task lifecycle values (published by the API as the TaskOut.state enum). */
export type TaskState =
  | "pending"
  | "assigned"
  | "submitted"
  | "checking"
  | "done"
  | "rejected"
  | "escalated"
  | "cancelled"
  | "skipped"
  | "upcoming";

export type AgentDecision = "approved" | "rejected" | "retry" | "info" | "handoff_human";

/** One line in the live "Agent activity" panel (P2.3 agent-steps item). */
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

/**
 * A row in the mock "my tasks" inbox. Until `GET /me/tasks` exists these come from
 * `src/mocks/data.ts`; the contract shape adds `case_ref`, `sla_ratio` and `overdue`.
 */
export interface MyTask {
  id: number;
  case_id: number;
  case_ref: string;
  branch_code: string;
  branch_name: string;
  asset_kind: AssetKind;
  step_name: string;
  step_type: StepType;
  state: TaskState;
  /** ISO date-time when the task was assigned; SLA progress runs from here to due_at. */
  assigned_at: string;
  due_at: string;
  requires_evidence: boolean;
  attempts: number;
  return_reason: string | null;
  expiry_date: string;
  days_left: number;
}
