/**
 * Mock data for the screens still waiting on backend endpoints: the "my tasks" inbox
 * (GET /me/tasks), the agent activity panel and the robot panel. Contract-backed
 * screens (assets, cases, dashboard) call the real API.
 */
import type { AssetKind, MyTask, StepType, TaskState } from "@/types";

const DAY_MS = 24 * 60 * 60 * 1000;
const HOUR_MS = 60 * 60 * 1000;

interface TaskSeed {
  branchCode: string;
  branchName: string;
  kind: AssetKind;
  stepName: string;
  stepType: StepType;
  state: TaskState;
  daysLeft: number;
  slaHours: number;
  usedFraction: number;
  evidence: boolean;
  attempts?: number;
  reason?: string;
}

const SEEDS: TaskSeed[] = [
  { branchCode: "RYD-001", branchName: "فرع العليا", kind: "balady", stepName: "السداد عبر سداد", stepType: "human",
    state: "assigned", daysLeft: 5, slaHours: 48, usedFraction: 1.7, evidence: true },
  { branchCode: "RYD-002", branchName: "فرع الملقا", kind: "civil_defense", stepName: "استكمال المستندات الناقصة", stepType: "human",
    state: "rejected", daysLeft: 22, slaHours: 120, usedFraction: 1.1, evidence: true, attempts: 1,
    reason: "عقد الإيجار المرفوع منتهي، ارفع النسخة المجددة." },
  { branchCode: "RYD-003", branchName: "فرع النسيم", kind: "balady", stepName: "موافقة نفاذ", stepType: "human",
    state: "assigned", daysLeft: 41, slaHours: 5 / 60, usedFraction: 0.6, evidence: false },
  { branchCode: "JED-001", branchName: "فرع التحلية", kind: "signboard", stepName: "السداد عبر سداد", stepType: "human",
    state: "assigned", daysLeft: 58, slaHours: 48, usedFraction: 0.2, evidence: true },
  { branchCode: "JED-002", branchName: "فرع الصفا", kind: "commercial_register", stepName: "استكمال المستندات الناقصة", stepType: "human",
    state: "escalated", daysLeft: 12, slaHours: 48, usedFraction: 1.6, evidence: true, attempts: 2 },
  { branchCode: "DMM-001", branchName: "فرع الشاطئ", kind: "balady", stepName: "التحقق من السداد على البوابة", stepType: "agent_check",
    state: "submitted", daysLeft: 33, slaHours: 48, usedFraction: 0.7, evidence: true },
];

/** Local YYYY-MM-DD (toISOString would shift to UTC and lose a day in UTC+3). */
function isoDate(d: Date): string {
  const pad = (n: number): string => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function buildMockTasks(now: Date = new Date()): MyTask[] {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return SEEDS.map((seed, i) => {
    const id = i + 1;
    const slaMs = seed.slaHours * HOUR_MS;
    const assignedAt = new Date(now.getTime() - seed.usedFraction * slaMs);
    const expiry = new Date(today.getTime() + seed.daysLeft * DAY_MS);
    return {
      id,
      case_id: id,
      case_ref: `BW-CASE-${String(120 + id).padStart(6, "0")}`,
      branch_code: seed.branchCode,
      branch_name: seed.branchName,
      asset_kind: seed.kind,
      step_name: seed.stepName,
      step_type: seed.stepType,
      state: seed.state,
      assigned_at: assignedAt.toISOString(),
      due_at: new Date(assignedAt.getTime() + slaMs).toISOString(),
      requires_evidence: seed.evidence,
      attempts: seed.attempts ?? 0,
      return_reason: seed.reason ?? null,
      expiry_date: isoDate(expiry),
      days_left: seed.daysLeft,
    };
  });
}
