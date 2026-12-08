/**
 * Status tones shared by every screen:
 * ok = green (healthy), warning = yellow (approaching),
 * escalated = orange (escalation), danger = red (expired / at risk).
 */
export type StatusTone = "ok" | "warning" | "escalated" | "danger";

export const TONE_SEVERITY: Record<StatusTone, number> = {
  ok: 0,
  warning: 1,
  escalated: 2,
  danger: 3,
};

/**
 * Days-left thresholds: <= 90 warning, <= 30 escalated, <= 7 danger.
 * app/rules.py has four tiers (90 info / 60 warn / 30 escalate / 7 critical); the UI has
 * only one yellow tone, so the 90 and 60 tiers are deliberately merged into "warning".
 */
export const DAYS_LEFT_THRESHOLDS = { warning: 90, escalated: 30, danger: 7 } as const;

export function toneFromDaysLeft(daysLeft: number): StatusTone {
  if (daysLeft <= DAYS_LEFT_THRESHOLDS.danger) return "danger";
  if (daysLeft <= DAYS_LEFT_THRESHOLDS.escalated) return "escalated";
  if (daysLeft <= DAYS_LEFT_THRESHOLDS.warning) return "warning";
  return "ok";
}

/**
 * SLA stage from the API (`sla_stage`, computed by app/services/sla.py; DESIGN §5):
 * 0 none yet, 1 reminder, 2 overdue, 3 escalated; null = the task has no SLA.
 * The screens never compute it from `sla_ratio`.
 */
export type SlaStage = 0 | 1 | 2 | 3;

const SLA_STAGE_TONES: Record<SlaStage, StatusTone> = { 0: "ok", 1: "warning", 2: "escalated", 3: "danger" };

export function toneFromSlaStage(stage: number | null): StatusTone {
  return stage !== null && stage in SLA_STAGE_TONES ? SLA_STAGE_TONES[stage as SlaStage] : "ok";
}

/** The SLA badge of a task ("tasks.slaStage1..3"), or null at stage 0 / without an SLA. */
export function slaStageBadge(stage: number | null): { tone: StatusTone; key: string } | null {
  if (stage !== 1 && stage !== 2 && stage !== 3) return null;
  return { tone: SLA_STAGE_TONES[stage], key: `tasks.slaStage${stage}` };
}

export function worstTone(...tones: StatusTone[]): StatusTone {
  return tones.reduce<StatusTone>(
    (worst, t) => (TONE_SEVERITY[t] > TONE_SEVERITY[worst] ? t : worst),
    "ok",
  );
}

/** A task's tone: the worse of its SLA stage tone (from the API) and its asset's expiry tone. */
export function taskTone(task: { sla_stage: number | null; days_left: number }): StatusTone {
  return worstTone(toneFromSlaStage(task.sla_stage), toneFromDaysLeft(task.days_left));
}
