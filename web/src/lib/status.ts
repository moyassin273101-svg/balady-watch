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

/** SLA thresholds as a fraction of the SLA (DESIGN.md §5: 50% / 100% / 150%). */
export const SLA_THRESHOLDS = { warning: 0.5, escalated: 1, danger: 1.5 } as const;

export function toneFromDaysLeft(daysLeft: number): StatusTone {
  if (daysLeft <= DAYS_LEFT_THRESHOLDS.danger) return "danger";
  if (daysLeft <= DAYS_LEFT_THRESHOLDS.escalated) return "escalated";
  if (daysLeft <= DAYS_LEFT_THRESHOLDS.warning) return "warning";
  return "ok";
}

/** Fraction of the SLA already used (0 = just opened, 1 = due now, >1 = overdue). */
export function slaProgress(openedAt: string, dueAt: string, now: Date = new Date()): number {
  const start = new Date(openedAt).getTime();
  const end = new Date(dueAt).getTime();
  if (end <= start) return now.getTime() >= end ? Number.POSITIVE_INFINITY : 0;
  return (now.getTime() - start) / (end - start);
}

export function toneFromSla(progress: number): StatusTone {
  if (progress >= SLA_THRESHOLDS.danger) return "danger";
  if (progress >= SLA_THRESHOLDS.escalated) return "escalated";
  if (progress >= SLA_THRESHOLDS.warning) return "warning";
  return "ok";
}

export function worstTone(...tones: StatusTone[]): StatusTone {
  return tones.reduce<StatusTone>(
    (worst, t) => (TONE_SEVERITY[t] > TONE_SEVERITY[worst] ? t : worst),
    "ok",
  );
}

/**
 * A task's tone: the worse of its SLA tone (the server's `sla_ratio`, null = no SLA yet)
 * and its asset's expiry tone.
 */
export function taskTone(task: { sla_ratio: number | null; days_left: number }): StatusTone {
  return worstTone(toneFromSla(task.sla_ratio ?? 0), toneFromDaysLeft(task.days_left));
}
