import type { CaseEvent, CaseState, RobotRun, RobotStepStatus } from "@/types";

interface DemoCase {
  id: number;
  opened_at: string;
  state: CaseState;
}

/**
 * Seed for the live agent feed. `at` is derived from the case's opened_at so the first
 * render is deterministic (the hook adds new events client-side after mount).
 */
export function buildAgentEvents(c: DemoCase): CaseEvent[] {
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

export function buildRobotRuns(c: Pick<DemoCase, "id" | "state">): RobotRun[] {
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
