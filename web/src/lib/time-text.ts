type Translate = (key: string, options?: Record<string, unknown>) => string;

const HOUR_MS = 60 * 60 * 1000;
const DAY_MS = 24 * HOUR_MS;

/** "باقي 12 يوم" / "منتهي من 3 يوم" / "ينتهي النهارده". */
export function daysLeftText(daysLeft: number, t: Translate): string {
  if (daysLeft === 0) return t("time.expiresToday");
  if (daysLeft < 0) return t("time.expiredAgo", { count: -daysLeft });
  return t("time.daysLeft", { count: daysLeft });
}

/** Coarse human duration: days if ≥ 1 day, else hours, else minutes. */
export function durationText(ms: number, t: Translate): string {
  const abs = Math.abs(ms);
  if (abs >= DAY_MS) return t("time.days", { count: Math.round(abs / DAY_MS) });
  if (abs >= HOUR_MS) return t("time.hours", { count: Math.round(abs / HOUR_MS) });
  return t("time.minutes", { count: Math.max(1, Math.round(abs / 60000)) });
}

/** "الموعد خلال 5 ساعة" or "متأخرة 2 يوم". */
export function dueText(dueAt: string, now: Date, t: Translate): string {
  const diff = new Date(dueAt).getTime() - now.getTime();
  return diff >= 0
    ? t("time.dueIn", { value: durationText(diff, t) })
    : t("time.overdueBy", { value: durationText(diff, t) });
}
