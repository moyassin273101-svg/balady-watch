/**
 * The license-status dashboard (P3) on the backend's API: GET /dashboard/licenses (counts)
 * and GET /dashboard/actions (the ranked action list, paged on the server). Every shape is
 * the generated contract (`@/types`); this file only holds the page's own helpers.
 */
import { assetHref } from "@/lib/asset-status";
import { zGetLicenseDashboardDashboardLicensesGetQuery } from "@/schemas/generated/zod.gen";
import type { ActionItem, BandCounts, CountsGroup } from "@/types";

export type LicenseBand = keyof BandCounts;

/** Every band, most severe first: a license is counted in exactly one (the server's rule). */
export const LICENSE_BANDS = ["suspended", "cancelled", "expired", "in_renewal", "d0_30", "d31_60", "d61_90", "valid"] as const satisfies readonly LicenseBand[];

/** The order of the cards on the page (design): valid first, then by days, then the blocked. */
export const CARD_ORDER: readonly LicenseBand[] = ["valid", "d0_30", "d31_60", "d61_90", "in_renewal", "expired", "suspended", "cancelled"];
/** The status cards, four to a row, the most urgent first (Deraah design, owner 2026-12-20). */
export const CARD_GRID_ORDER: readonly LicenseBand[] = ["expired", "d0_30", "d31_60", "d61_90", "in_renewal", "suspended", "cancelled", "valid"];

/** The region key of branches without a region: `region=-` on every dashboard and list route. */
export const NO_REGION = "-";

/** Rows of «تحتاج تدخّل» per page. */
export const ACTIONS_PAGE_SIZE = 10;

/** The band of one license: a manual status first, then the days left (server-computed). */
export function bandOf(license: { status: string; days_left: number }): LicenseBand {
  if (license.status === "suspended" || license.status === "cancelled") return license.status;
  if (license.days_left < 0 || license.status === "expired") return "expired";
  if (license.status === "in_renewal") return "in_renewal";
  if (license.days_left <= 30) return "d0_30";
  if (license.days_left <= 60) return "d31_60";
  if (license.days_left <= 90) return "d61_90";
  return "valid";
}

/** Whole percent of the total, 0 for an empty total. */
export function percentOf(count: number, total: number): number {
  return total > 0 ? Math.round((count * 100) / total) : 0;
}

/** Urgency of a group: its worst bands weigh most (regions and kinds are sorted by it). */
export function urgency(counts: BandCounts): number[] {
  return [counts.expired + counts.d0_30, counts.suspended + counts.cancelled, counts.d31_60, counts.d61_90];
}

export function byUrgency(a: CountsGroup, b: CountsGroup): number {
  const [x, y] = [urgency(a.counts), urgency(b.counts)];
  for (let i = 0; i < x.length; i += 1) if (x[i] !== y[i]) return y[i] - x[i];
  return a.label.localeCompare(b.label, "ar");
}

/** A region from the address bar, as the API accepts it (`-` included), else none. */
export function regionParam(value: string | null): string | null {
  if (!value) return null;
  return zGetLicenseDashboardDashboardLicensesGetQuery.shape.region.safeParse(value).success ? value : null;
}

/** Where a card leads: the assets list with the same band and region, so its total is the card's count. */
export function bandHref(band: LicenseBand, region: string | null = null): string {
  const query = new URLSearchParams({ band });
  if (region) query.set("region", region);
  return `/assets?${query.toString()}`;
}

export function isBand(value: string | null): value is LicenseBand {
  return value !== null && (LICENSE_BANDS as readonly string[]).includes(value);
}

/** The query of a dashboard route: the region when one is chosen, plus extra parameters. */
export function dashboardQuery(region: string | null, extra: Record<string, number> = {}): string {
  const query = new URLSearchParams();
  if (region) query.set("region", region);
  for (const [name, value] of Object.entries(extra)) query.set(name, String(value));
  const text = query.toString();
  return text ? `?${text}` : "";
}

/** Where an action opens: its target (the running case, else the license). */
export function actionHref(item: Pick<ActionItem, "target" | "branch_code" | "kind">): string {
  if (item.target.type === "case") return `/cases/${item.target.id}`;
  return assetHref({ id: item.target.id, branch_code: item.branch_code, kind: item.kind });
}

/** Task reasons show the task's due time; license reasons show the days left. */
export function isTaskReason(reason: ActionItem["reason"]): boolean {
  return reason === "overdue_task" || reason === "waiting_on_person";
}
