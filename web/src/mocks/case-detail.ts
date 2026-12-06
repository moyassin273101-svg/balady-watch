import type { CaseEvent, CaseOut, RobotRun, RobotStepStatus, StepType, TimelineStepView, TimelineUiState } from "@/types";

interface StepDef {
  name: string;
  type: StepType;
}

/** Default renewal sequence (DESIGN.md §3). */
const DEFAULT_STEPS: StepDef[] = [
  { name: "فحص المتطلبات", type: "agent_check" },
  { name: "استكمال المستندات الناقصة", type: "human" },
  { name: "تقديم طلب التجديد", type: "robot" },
  { name: "موافقة نفاذ", type: "human" },
  { name: "اعتماد الرسوم", type: "approval" },
  { name: "السداد عبر سداد", type: "human" },
  { name: "التحقق من السداد على البوابة", type: "agent_check" },
  { name: "متابعة الطلب يوميًا", type: "robot" },
  { name: "تنزيل الرخصة وتحديث تاريخ الانتهاء", type: "robot" },
  { name: "إغلاق الحالة وأرشفة المستندات", type: "agent_check" },
];

const MAINTENANCE_STEPS: StepDef[] = [
  { name: "فحص المتطلبات", type: "agent_check" },
  { name: "استكمال المستندات الناقصة", type: "human" },
  { name: "اعتماد عرض المورد", type: "approval" },
  { name: "تقديم طلب التجديد", type: "robot" },
  { name: "اعتماد الرسوم", type: "approval" },
  { name: "السداد عبر سداد", type: "human" },
  { name: "التحقق من السداد على البوابة", type: "agent_check" },
  { name: "متابعة الطلب يوميًا", type: "robot" },
  { name: "تنزيل العقد وتحديث تاريخ الانتهاء", type: "robot" },
  { name: "إغلاق الحالة وأرشفة المستندات", type: "agent_check" },
];

const HOUR_MS = 60 * 60 * 1000;

function sequenceFor(c: CaseOut): StepDef[] {
  const base = c.asset_kind === "maintenance_contract" ? MAINTENANCE_STEPS : DEFAULT_STEPS;
  if (c.current_step_name && !base.some((step) => step.name === c.current_step_name)) {
    return [...base.slice(0, 3), { name: c.current_step_name, type: c.current_step_type ?? "human" }, ...base.slice(3)];
  }
  return base;
}

/** Deterministic timeline for a case; no timers, safe to render on the server. */
export function buildCaseSteps(c: CaseOut): TimelineStepView[] {
  const defs = sequenceFor(c);
  const currentIdx = c.current_step_name ? defs.findIndex((d) => d.name === c.current_step_name) : -1;
  const openedMs = new Date(c.opened_at).getTime();

  return defs.map((def, i) => {
    let state: TimelineUiState;
    if (c.state === "closed") {
      state = "done";
    } else if (c.state === "cancelled") {
      state = i < Math.max(1, currentIdx) ? "done" : "skipped";
    } else if (currentIdx === -1) {
      state = i === 0 ? "active" : "not_started";
    } else if (i < currentIdx) {
      state = "done";
    } else if (i === currentIdx) {
      state = "active";
    } else if (i === currentIdx + 1) {
      state = "upcoming";
    } else {
      state = "not_started";
    }

    return {
      seq: i + 1,
      name: def.name,
      type: def.type,
      state,
      assignee:
        (def.type === "human" || def.type === "approval") && i === currentIdx ? c.assignee_name : null,
      at: state === "done" ? new Date(openedMs + i * 6 * HOUR_MS).toISOString() : null,
    };
  });
}

/**
 * Seed for the live agent feed. `at` is derived from the case's opened_at so the first
 * render is deterministic (the hook adds new events client-side after mount).
 */
export function buildAgentEvents(c: Pick<CaseOut, "id" | "opened_at" | "state">): CaseEvent[] {
  const base = new Date(c.opened_at).getTime();
  const at = (minutes: number): string => new Date(base + minutes * 60_000).toISOString();

  const events: CaseEvent[] = [
    {
      id: `${c.id}-e1`,
      at: at(1),
      tool: "فحص القواعد",
      summary: "رصد قرب انتهاء الأصل وبدء دورة التجديد تلقائيًا.",
      decision: "info",
      confidence: 0.99,
    },
    {
      id: `${c.id}-e2`,
      at: at(4),
      tool: "OCR · PaddleOCR",
      summary: "قراءة عقد الإيجار واستخراج تاريخ الانتهاء ورقم الأصل.",
      decision: "info",
      confidence: 0.91,
    },
    {
      id: `${c.id}-e3`,
      at: at(9),
      tool: "LLM · Gemini",
      summary: "مطابقة بيانات المستند مع متطلبات بلدي؛ المستندات مكتملة وصالحة.",
      decision: "approved",
      confidence: 0.88,
    },
    {
      id: `${c.id}-e4`,
      at: at(18),
      tool: "Playwright · بوابة بلدي",
      summary: "تسجيل الدخول وفتح طلب التجديد والتحقق من الخطوة الحالية.",
      decision: "info",
      confidence: 0.95,
    },
    {
      id: `${c.id}-e5`,
      at: at(27),
      tool: "فحص القواعد",
      summary: "مطابقة المبلغ المدفوع مع الرسوم المطلوبة في البوابة.",
      decision: "retry",
      confidence: 0.72,
    },
    {
      id: `${c.id}-e6`,
      at: at(41),
      tool: "Playwright · بوابة بلدي",
      summary: "إعادة قراءة إيصال السداد وتأكيد نجاح العملية.",
      decision: "approved",
      confidence: 0.93,
    },
  ];

  if (c.state === "cancelled") {
    events.push({
      id: `${c.id}-e7`,
      at: at(50),
      tool: "LLM · Claude",
      summary: "إلغاء الحالة بناءً على طلب الفرع وإيقاف الخطوات المتبقية.",
      decision: "rejected",
      confidence: 0.97,
    });
  } else {
    events.push({
      id: `${c.id}-e7`,
      at: at(50),
      tool: "LLM · Claude",
      summary: "تلخيص نتيجة التحقق وتحديث حالة الخطوة الحالية.",
      decision: "approved",
      confidence: 0.9,
    });
  }

  return events;
}

const ROBOT_STEP_NAMES = [
  "تسجيل الدخول إلى بوابة بلدي",
  "فتح طلب التجديد",
  "رفع المستندات المطلوبة",
  "تأكيد السداد",
  "تنزيل الرخصة الجديدة",
];

export function buildRobotRuns(c: CaseOut): RobotRun[] {
  const status = c.state === "closed" ? "done" : c.state === "cancelled" ? "failed" : "running";

  const steps = ROBOT_STEP_NAMES.map((name, i) => {
    let stepStatus: RobotStepStatus;
    if (c.state === "closed") {
      stepStatus = "success";
    } else if (c.state === "cancelled") {
      stepStatus = i < 2 ? "success" : i === 2 ? "failed" : "queued";
    } else {
      stepStatus = i < 2 ? "success" : i === 2 ? "running" : "queued";
    }
    return {
      seq: i + 1,
      name,
      status: stepStatus,
      screenshot: stepStatus === "success" ? `balady-step-${i + 1}.png` : null,
    };
  });

  return [{ id: c.id, robot: "UiPath · Balady_License", status, steps }];
}
