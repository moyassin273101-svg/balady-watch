type Translate = (key: string, options?: Record<string, unknown>) => string;

const HOUR_MS = 60 * 60 * 1000;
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

/** Coarse human duration: days if >= 1 day, else hours, else minutes. */
export function durationText(ms: number, t: Translate): string {
  const abs = Math.abs(ms);
  if (abs >= DAY_MS) return countText("plural.days", Math.round(abs / DAY_MS), t);
  if (abs >= HOUR_MS) return countText("plural.hours", Math.round(abs / HOUR_MS), t);
  return countText("plural.minutes", Math.max(1, Math.round(abs / 60000)), t);
}

/** "المتبقي على الموعد 5 ساعات" or "التأخير يومان". */
export function dueText(dueAt: string, now: Date, t: Translate): string {
  const diff = new Date(dueAt).getTime() - now.getTime();
  return diff >= 0
    ? t("time.dueIn", { value: durationText(diff, t) })
    : t("time.overdueBy", { value: durationText(diff, t) });
}
