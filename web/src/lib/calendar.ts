/**
 * The expiry calendar (/calendar): a month of licenses by expiry day, read from GET /assets
 * only. Pure helpers: the month grid (weeks start on Saturday), grouping by day, the «+N»
 * overflow, the chip tone, the month summary and the address-bar filters. Every day is a
 * "YYYY-MM-DD" string; the arithmetic lives in @/lib/datetime.
 */
import { KINDS } from "@/app/assets/filters";
import type { PillTone } from "@/components/ui/status-pill";
import { addDays, calendarDay, daysBetween, daysInMonth, weekColumn } from "@/lib/datetime";
import { zGetAssetsAssetsGetQuery } from "@/schemas/generated/zod.gen";
import { NO_REGION } from "@/lib/license-dashboard";
import type { AssetItem, BranchOut } from "@/types";

export interface YearMonth {
  year: number;
  /** 1-12 */
  month: number;
}

/** Chips shown in a day cell; the rest are behind «+N». */
export const MAX_CHIPS = 3;

/** The month of a day ("YYYY-MM-DD"). */
export function monthOf(day: string): YearMonth {
  return { year: Number(day.slice(0, 4)), month: Number(day.slice(5, 7)) };
}

export function monthParam({ year, month }: YearMonth): string {
  return `${year}-${String(month).padStart(2, "0")}`;
}

/** "YYYY-MM" from the address bar, years 2000-2100; null otherwise. */
export function parseMonthParam(value: string | null): YearMonth | null {
  const match = value ? /^(\d{4})-(\d{2})$/.exec(value) : null;
  if (!match) return null;
  const [year, month] = [Number(match[1]), Number(match[2])];
  return year >= 2000 && year <= 2100 && month >= 1 && month <= 12 ? { year, month } : null;
}

/** GET /assets `expires_within` maximum (openapi.json). */
export const MAX_DAYS_AHEAD = 3650;
/** The first month the calendar opens. */
export const FIRST_MONTH: YearMonth = { year: 2000, month: 1 };

export function compareMonths(a: YearMonth, b: YearMonth): number {
  return a.year * 12 + a.month - (b.year * 12 + b.month);
}

/** The last month the API can return whole: every day within MAX_DAYS_AHEAD of today. */
export function lastMonth(today: string): YearMonth {
  const limit = addDays(today, MAX_DAYS_AHEAD) ?? today;
  const ym = monthOf(limit);
  return monthBounds(ym).last === limit ? ym : shiftMonth(ym, -1);
}

/** The month from the address bar when the calendar can show it whole, else today's month. */
export function readMonth(value: string | null, today: string): YearMonth {
  const asked = parseMonthParam(value);
  const fits = asked !== null && compareMonths(asked, FIRST_MONTH) >= 0 && compareMonths(asked, lastMonth(today)) <= 0;
  return fits ? asked : monthOf(today);
}

export function shiftMonth({ year, month }: YearMonth, delta: number): YearMonth {
  const index = year * 12 + (month - 1) + delta;
  return { year: Math.floor(index / 12), month: (index % 12) + 1 };
}

/** First and last day of the month. */
export function monthBounds({ year, month }: YearMonth): { first: string; last: string } {
  return {
    first: calendarDay(year, month, 1) as string,
    last: calendarDay(year, month, daysInMonth(year, month)) as string,
  };
}

/**
 * The month as weeks of seven cells, Saturday first (RTL: the first column is on the right).
 * Cells outside the month are null; every week is full.
 */
export function monthGrid(ym: YearMonth): (string | null)[][] {
  const { first } = monthBounds(ym);
  const days = daysInMonth(ym.year, ym.month);
  const cells: (string | null)[] = Array.from({ length: weekColumn(first) }, () => null);
  for (let day = 1; day <= days; day += 1) cells.push(calendarDay(ym.year, ym.month, day));
  while (cells.length % 7 !== 0) cells.push(null);
  return Array.from({ length: cells.length / 7 }, (_, week) => cells.slice(week * 7, week * 7 + 7));
}

/**
 * The day a key moves the focus to, inside the month (null: the key is not a move, or it
 * would leave the month). RTL: ArrowLeft is the next day, ArrowRight the previous one;
 * ArrowUp / ArrowDown a week; Home / End the week's Saturday / Friday.
 */
export function moveFocus(day: string, key: string, ym: YearMonth): string | null {
  const column = weekColumn(day);
  const steps: Record<string, number> = {
    ArrowLeft: 1,
    ArrowRight: -1,
    ArrowUp: -7,
    ArrowDown: 7,
    Home: -column,
    End: 6 - column,
  };
  if (!(key in steps) || column < 0) return null;
  const target = addDays(day, steps[key]);
  const { first, last } = monthBounds(ym);
  if (!target) return null;
  const inMonth = (daysBetween(first, target) ?? -1) >= 0 && (daysBetween(target, last) ?? -1) >= 0;
  if (inMonth) return target;
  // Home / End stop at the month's edge; the arrows stay on the day.
  if (key === "Home") return first;
  if (key === "End") return last;
  return null;
}

/** The month's licenses by expiry day, each day in the list's order (soonest first, then id). */
export function groupByDay(items: readonly AssetItem[], ym: YearMonth): Map<string, AssetItem[]> {
  const prefix = `${monthParam(ym)}-`;
  const days = new Map<string, AssetItem[]>();
  for (const item of items) {
    if (!item.expiry_date.startsWith(prefix)) continue;
    days.set(item.expiry_date, [...(days.get(item.expiry_date) ?? []), item]);
  }
  return days;
}

/** The chips a cell shows and how many more sit behind «+N». */
export function overflow<T>(items: readonly T[], max = MAX_CHIPS): { shown: T[]; more: number } {
  return { shown: items.slice(0, max), more: Math.max(0, items.length - max) };
}

export type ExpiryBand = "expired" | "within30" | "within90" | "ok";

/** The chip's band by the server's `days_left`: expired, ≤ 30, ≤ 90, later. */
export function expiryBand(daysLeft: number): ExpiryBand {
  if (daysLeft < 0) return "expired";
  if (daysLeft <= 30) return "within30";
  if (daysLeft <= 90) return "within90";
  return "ok";
}

/** The status-pill tone of each band (the colour is never alone: the band's text is shown too). */
export const BAND_TONE: Record<ExpiryBand, PillTone> = {
  expired: "danger",
  within30: "escalated",
  within90: "warning",
  ok: "ok",
};

/** «قيد التجديد»: the system's status (and the older `renewing`, shown the same way). */
export function isRenewing(item: Pick<AssetItem, "status">): boolean {
  return item.status === "in_renewal" || item.status === "renewing";
}

/** The side list: count by kind (most first) and the licenses already in renewal. */
export function monthSummary(days: Map<string, AssetItem[]>): { byKind: [string, number][]; renewing: AssetItem[] } {
  const counts = new Map<string, number>();
  const renewing: AssetItem[] = [];
  for (const items of days.values()) {
    for (const item of items) {
      counts.set(item.kind, (counts.get(item.kind) ?? 0) + 1);
      if (isRenewing(item)) renewing.push(item);
    }
  }
  const byKind = [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  return { byKind, renewing };
}

export interface CalendarFilters {
  region: string | null;
  branch: string | null;
  kind: string | null;
}

const query = zGetAssetsAssetsGetQuery.shape;
const valid = (schema: { safeParse: (v: unknown) => { success: boolean } }, value: string | null): string | null =>
  value && schema.safeParse(value).success ? value : null;

/** The filters from the address bar, as the API accepts them; anything else is dropped. */
export function readFilters(params: { get: (name: string) => string | null }): CalendarFilters {
  const kind = params.get("kind");
  return {
    region: valid(query.region, params.get("region")),
    branch: valid(query.branch_code, params.get("branch")),
    kind: kind && (KINDS as readonly string[]).includes(kind) ? kind : null,
  };
}

/** The address-bar query of a month and its filters (codes only: no token, no personal data). */
export function calendarHref(ym: YearMonth, filters: CalendarFilters): string {
  const params = new URLSearchParams({ month: monthParam(ym) });
  if (filters.region) params.set("region", filters.region);
  if (filters.branch) params.set("branch", filters.branch);
  if (filters.kind) params.set("kind", filters.kind);
  return `/calendar?${params.toString()}`;
}

/**
 * GET /assets parameters that end at the month's last day. The API has no "from" date, so
 * the lower end is the list's order (soonest expiry first): see calendar-api.ts.
 * A month that ends before today: `expired=true` (expiry < today); otherwise
 * `expires_within` = days from today to the month's last day (expired ones included).
 */
export function monthQuery(ym: YearMonth, today: string, filters: CalendarFilters): URLSearchParams {
  const params = new URLSearchParams();
  const ahead = daysBetween(today, monthBounds(ym).last) ?? 0;
  if (ahead < 0) params.set("expired", "true");
  else params.set("expires_within", String(Math.min(ahead, MAX_DAYS_AHEAD)));
  if (filters.region) params.set("region", filters.region);
  if (filters.branch) params.set("branch_code", filters.branch);
  if (filters.kind) params.set("kind", filters.kind);
  return params;
}

/** The regions of the user's branches (from GET /branches), by name; «بدون منطقة» when one has none. */
export function regionOptions(branches: readonly BranchOut[]): { code: string; name: string | null }[] {
  const regions = new Map<string, string | null>();
  for (const branch of branches) {
    if (branch.region) regions.set(branch.region.code, branch.region.name);
    else regions.set(NO_REGION, null);
  }
  return [...regions.entries()]
    .map(([code, name]) => ({ code, name }))
    .sort((a, b) => (a.name ?? "\uFFFF").localeCompare(b.name ?? "\uFFFF", "ar"));
}
