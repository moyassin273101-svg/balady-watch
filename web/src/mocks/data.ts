/**
 * Mock data for the scaffold. Dates are relative to "now" so the status colours stay
 * meaningful. Branch and asset shapes follow the API contract; cases and tasks follow
 * the provisional types (see src/types/provisional.ts).
 */
import type {
  AssetKind,
  BranchOut,
  CaseOut,
  CaseState,
  CurrentUser,
  LicenseOut,
  StepType,
  TaskOut,
  TaskState,
} from "@/types";

const DAY_MS = 24 * 60 * 60 * 1000;
const HOUR_MS = 60 * 60 * 1000;

export const CURRENT_USER: CurrentUser = {
  name: "أحمد الزهراني",
  email: "ahmed@example.com",
  roles: ["branch_officer", "accountant"],
};

export const BRANCHES: BranchOut[] = [
  { id: 1, code: "RYD-001", name: "فرع العليا", city: "الرياض", municipality: "أمانة الرياض" },
  { id: 2, code: "RYD-002", name: "فرع الملقا", city: "الرياض", municipality: "أمانة الرياض" },
  { id: 3, code: "RYD-003", name: "فرع النسيم", city: "الرياض", municipality: "أمانة الرياض" },
  { id: 4, code: "JED-001", name: "فرع التحلية", city: "جدة", municipality: "أمانة جدة" },
  { id: 5, code: "JED-002", name: "فرع الصفا", city: "جدة", municipality: "أمانة جدة" },
  { id: 6, code: "DMM-001", name: "فرع الشاطئ", city: "الدمام", municipality: "أمانة الشرقية" },
  { id: 7, code: "MKK-001", name: "فرع العزيزية", city: "مكة المكرمة", municipality: "أمانة العاصمة المقدسة" },
  { id: 8, code: "MED-001", name: "فرع قباء", city: "المدينة المنورة", municipality: "أمانة المدينة المنورة" },
];

interface CaseSeed {
  branchId: number;
  kind: AssetKind;
  daysLeft: number;
  state: CaseState;
  step: { name: string; type: StepType } | null;
  assignee: string | null;
  task?: { state: TaskState; slaHours: number; usedFraction: number; evidence: boolean; attempts?: number; reason?: string };
}

const OTHER = { manager: "سارة القحطاني", finance: "خالد العتيبي", account: "منى الشهري" };

const SEEDS: CaseSeed[] = [
  { branchId: 1, kind: "balady", daysLeft: 5, state: "escalated", step: { name: "السداد عبر سداد", type: "human" }, assignee: CURRENT_USER.name,
    task: { state: "assigned", slaHours: 48, usedFraction: 1.7, evidence: true } },
  { branchId: 2, kind: "civil_defense", daysLeft: 22, state: "waiting_human", step: { name: "استكمال المستندات الناقصة", type: "human" }, assignee: CURRENT_USER.name,
    task: { state: "rejected", slaHours: 120, usedFraction: 1.1, evidence: true, attempts: 1, reason: "عقد الإيجار المرفوع منتهي، ارفع النسخة المجددة." } },
  { branchId: 3, kind: "balady", daysLeft: 41, state: "waiting_human", step: { name: "موافقة نفاذ", type: "human" }, assignee: CURRENT_USER.name,
    task: { state: "assigned", slaHours: 5 / 60, usedFraction: 0.6, evidence: false } },  // DESIGN.md §3: 5 minutes
  { branchId: 4, kind: "signboard", daysLeft: 58, state: "waiting_human", step: { name: "السداد عبر سداد", type: "human" }, assignee: CURRENT_USER.name,
    task: { state: "assigned", slaHours: 48, usedFraction: 0.2, evidence: true } },
  { branchId: 5, kind: "commercial_register", daysLeft: 74, state: "waiting_human", step: { name: "استكمال المستندات الناقصة", type: "human" }, assignee: CURRENT_USER.name,
    task: { state: "assigned", slaHours: 120, usedFraction: 0.1, evidence: true } },
  { branchId: 6, kind: "balady", daysLeft: 33, state: "in_progress", step: { name: "التحقق من السداد على البوابة", type: "agent_check" }, assignee: CURRENT_USER.name,
    task: { state: "submitted", slaHours: 48, usedFraction: 0.7, evidence: true } },
  { branchId: 7, kind: "balady", daysLeft: 88, state: "open", step: { name: "فحص المتطلبات", type: "agent_check" }, assignee: null },
  { branchId: 8, kind: "civil_defense", daysLeft: 63, state: "in_progress", step: { name: "تقديم طلب التجديد", type: "robot" }, assignee: null },
  { branchId: 2, kind: "maintenance_contract", daysLeft: 50, state: "waiting_human", step: { name: "اعتماد عرض المورد", type: "approval" }, assignee: OTHER.finance,
    task: { state: "assigned", slaHours: 48, usedFraction: 0.4, evidence: false } },
  { branchId: 4, kind: "balady", daysLeft: 12, state: "escalated", step: { name: "اعتماد الرسوم", type: "approval" }, assignee: OTHER.finance,
    task: { state: "assigned", slaHours: 48, usedFraction: 1.6, evidence: false } },
  { branchId: 1, kind: "cleaning_contract", daysLeft: 80, state: "open", step: null, assignee: null },
  { branchId: 6, kind: "commercial_register", daysLeft: 27, state: "in_progress", step: { name: "متابعة الطلب يوميًا", type: "robot" }, assignee: null },
  { branchId: 3, kind: "signboard", daysLeft: 45, state: "waiting_human", step: { name: "السداد عبر سداد", type: "human" }, assignee: OTHER.account,
    task: { state: "assigned", slaHours: 48, usedFraction: 0.9, evidence: true } },
  { branchId: 5, kind: "balady", daysLeft: 120, state: "closed", step: null, assignee: OTHER.manager },
  { branchId: 8, kind: "balady", daysLeft: 40, state: "in_progress", step: { name: "التحقق من السداد على البوابة", type: "agent_check" }, assignee: CURRENT_USER.name,
    task: { state: "checking", slaHours: 24, usedFraction: 0.5, evidence: false } },
  { branchId: 7, kind: "balady", daysLeft: 110, state: "closed", step: { name: "تنزيل الرخصة وتحديث تاريخ الانتهاء", type: "robot" }, assignee: OTHER.manager,
    task: { state: "done", slaHours: 24, usedFraction: 1, evidence: false } },
  { branchId: 2, kind: "balady", daysLeft: 70, state: "cancelled", step: null, assignee: OTHER.manager },
];

const TEMPLATE_BY_KIND: Record<AssetKind, string> = {
  balady: "balady_renewal",
  civil_defense: "civil_defense_renewal",
  commercial_register: "cr_renewal",
  signboard: "signboard_renewal",
  maintenance_contract: "maintenance_contract_renewal",
  cleaning_contract: "cleaning_contract_renewal",
  other: "generic_renewal",
};

/** Local YYYY-MM-DD (toISOString would shift to UTC and lose a day in UTC+3). */
function isoDate(d: Date): string {
  const pad = (n: number): string => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export interface MockDb {
  branches: BranchOut[];
  assets: LicenseOut[];
  cases: CaseOut[];
  tasks: TaskOut[];
}

export function buildMockDb(now: Date = new Date()): MockDb {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const assets: LicenseOut[] = [];
  const cases: CaseOut[] = [];
  const tasks: TaskOut[] = [];

  SEEDS.forEach((seed, i) => {
    const id = i + 1;
    const branch = BRANCHES.find((b) => b.id === seed.branchId)!;
    const expiry = new Date(today.getTime() + seed.daysLeft * DAY_MS);
    const assetNumber = `${seed.kind === "commercial_register" ? "10" : "4"}${String(4100230 + id * 731)}`;
    assets.push({
      id,
      branch_id: branch.id,
      branch_code: branch.code,
      type: seed.kind,
      number: assetNumber,
      issue_date: isoDate(new Date(expiry.getTime() - 365 * DAY_MS)),
      expiry_date: isoDate(expiry),
      days_left: seed.daysLeft,
      status: seed.state === "closed" || seed.state === "cancelled" ? "active" : "renewing",
    });

    const caseNumber = `BW-CASE-${String(120 + id).padStart(6, "0")}`;
    const openedAt = new Date(today.getTime() - Math.max(0, 90 - seed.daysLeft) * DAY_MS);
    cases.push({
      id,
      number: caseNumber,
      asset_id: id,
      asset_kind: seed.kind,
      asset_number: assetNumber,
      branch_code: branch.code,
      branch_name: branch.name,
      template_kind: TEMPLATE_BY_KIND[seed.kind],
      state: seed.state,
      current_step_name: seed.step?.name ?? null,
      current_step_type: seed.step?.type ?? null,
      assignee_name: seed.assignee,
      expiry_date: isoDate(expiry),
      days_left: seed.daysLeft,
      opened_at: openedAt.toISOString(),
      closed_at: seed.state === "closed" || seed.state === "cancelled" ? now.toISOString() : null,
    });

    if (seed.task && seed.step && seed.assignee) {
      const slaMs = seed.task.slaHours * HOUR_MS;
      const taskOpened = new Date(now.getTime() - seed.task.usedFraction * slaMs);
      tasks.push({
        id,
        case_id: id,
        case_number: caseNumber,
        branch_code: branch.code,
        branch_name: branch.name,
        asset_kind: seed.kind,
        step_name: seed.step.name,
        step_type: seed.step.type,
        assignee_name: seed.assignee,
        state: seed.task.state,
        opened_at: taskOpened.toISOString(),
        due_at: new Date(taskOpened.getTime() + slaMs).toISOString(),
        sla_hours: seed.task.slaHours,
        requires_evidence: seed.task.evidence,
        attempts: seed.task.attempts ?? 0,
        return_reason: seed.task.reason ?? null,
        expiry_date: isoDate(expiry),
        days_left: seed.daysLeft,
      });
    }
  });

  return { branches: [...BRANCHES], assets, cases, tasks };
}
