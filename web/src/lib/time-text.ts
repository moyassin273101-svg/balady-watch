import { apiTime } from "@/lib/datetime";

type Translate = (key: string, options?: Record<string, unknown>) => string;

const MINUTE_MS = 60 * 1000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;

const arabicPlural = new Intl.PluralRules("ar");

/**
 * Arabic count phrase with number agreement, e.g. يوم واحد / يومان / 3 أيام / 11 يومًا.
 * `baseKey` points to an object with zero/one/two/few/many/other entries.
 */
export function countText(baseKey: string, count: number, t: Translate): string {
  return t(`${baseKey}.${arabicPlural.select(count)}`, { count });
}

/** "المتبقي 12 يومًا" / "منتهٍ، مضى 3 أيام" / "ينتهي اليوم". */
export function daysLeftText(daysLeft: number, t: Translate): string {
  if (daysLeft === 0) return t("time.expiresToday");
  if (daysLeft < 0) return t("time.expiredAgo", { value: countText("plural.days", -daysLeft, t) });
  return t("time.daysLeft", { value: countText("plural.days", daysLeft, t) });
}

/**
 * Coarse human duration in days, hours or minutes. The unit is chosen after rounding
 * (23.6 h reads "يوم واحد", not "24 ساعة"), but every shown value is rounded once from
 * the raw duration, so 35.5 h reads "يوم واحد", not "يومان".
 */
export function durationText(ms: number, t: Translate): string {
  const abs = Math.abs(ms);
  const minutes = Math.max(1, Math.round(abs / MINUTE_MS));
  if (minutes < 60) return countText("plural.minutes", minutes, t);
  const hours = Math.round(abs / HOUR_MS);
  if (hours < 24) return countText("plural.hours", hours, t);
  return countText("plural.days", Math.round(abs / DAY_MS), t);
}

/** "المتبقي على الموعد 5 ساعات" or "التأخير يومان"; "—" when dueAt is invalid. */
export function dueText(dueAt: string, now: Date, t: Translate): string {
  const due = apiTime(dueAt);
  if (due === null) return "—";
  const diff = due - now.getTime();
  return diff >= 0
    ? t("time.dueIn", { value: durationText(diff, t) })
    : t("time.overdueBy", { value: durationText(diff, t) });
}
