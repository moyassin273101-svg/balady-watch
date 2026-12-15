/**
 * The license-status dashboard (P3). The types below are the API the backend is building
 * (one status per license with no overlap, counts by region and kind, a ranked action list,
 * `as_of` from the server); until it merges, `lib/dashboard-source.ts` fills them from the
 * routes that exist. Only that file changes when the real API arrives.
 */

/** One band per license, most severe first: a license is counted in exactly one. */
export const LICENSE_BANDS = ["suspended", "cancelled", "expired", "d0_30", "d31_60", "d61_90", "valid"] as const;
export type LicenseBand = (typeof LICENSE_BANDS)[number];
export type BandCounts = Record<LicenseBand, number>;

/** The order of the cards on the page (design): valid first, then by days, then the blocked. */
export const CARD_ORDER: readonly LicenseBand[] = ["valid", "d0_30", "d31_60", "d61_90", "expired", "suspended", "cancelled"];

export interface CountsGroup {
  /** Region code, or license kind key. */
  key: string;
  label: string;
  counts: BandCounts;
  total: number;
}

export interface DashboardScope {
  /** Every branch of the tenant (a global grant). */
  all: boolean;
  /** The region the page is filtered to, or the regions of the user's grants. */
  regions: { code: string; name: string }[];
  branches: number;
}

export interface CasesSummary {
  active: number;
  overdue_tasks: number;
  escalated: number;
}

export interface LicenseDashboard {
  /** When the server computed the numbers. */
  as_of: string;
  scope: DashboardScope;
  totals: BandCounts;
  total: number;
  by_region: CountsGroup[];
  by_kind: CountsGroup[];
  cases: CasesSummary;
}

export const ACTION_REASONS = ["expired_no_case", "expiring_no_case", "suspended", "cancelled", "expired_in_case"] as const;
export type ActionReason = (typeof ACTION_REASONS)[number];

export interface ActionItem {
  reason: ActionReason;
  asset_id: number;
  kind: string;
  kind_label: string;
  number: string | null;
  branch_code: string;
  branch_name: string;
  days_left: number;
  case_id: number | null;
}

export interface ActionPage {
  items: ActionItem[];
  total: number;
}

export function emptyCounts(): BandCounts {
  return { suspended: 0, cancelled: 0, expired: 0, d0_30: 0, d31_60: 0, d61_90: 0, valid: 0 };
}

/** The band of one license: a manual status first, then the days left (server-computed). */
export function bandOf(license: { status: string; days_left: number }): LicenseBand {
  if (license.status === "suspended" || license.status === "cancelled") return license.status;
  if (license.days_left < 0 || license.status === "expired") return "expired";
  if (license.days_left <= 30) return "d0_30";
  if (license.days_left <= 60) return "d31_60";
  if (license.days_left <= 90) return "d61_90";
  return "valid";
}

/** Whole percent of the total, 0 for an empty total. */
export function percentOf(count: number, total: number): number {
  return total > 0 ? Math.round((count * 100) / total) : 0;
}

/** Urgency of a group: its worst bands weigh most (regions are sorted by it). */
export function urgency(counts: BandCounts): number[] {
  return [counts.expired + counts.d0_30, counts.suspended + counts.cancelled, counts.d31_60, counts.d61_90];
}

export function byUrgency(a: CountsGroup, b: CountsGroup): number {
  const [x, y] = [urgency(a.counts), urgency(b.counts)];
  for (let i = 0; i < x.length; i += 1) if (x[i] !== y[i]) return y[i] - x[i];
  return a.label.localeCompare(b.label, "ar");
}

/** Where a card or bar leads: the assets list filtered to the band (and region). */
export function bandHref(band: LicenseBand, region: string | null = null): string {
  const query = new URLSearchParams({ band });
  if (region && region !== "-") query.set("region", region);
  return `/assets?${query.toString()}`;
}

export function isBand(value: string | null): value is LicenseBand {
  return value !== null && (LICENSE_BANDS as readonly string[]).includes(value);
}

/**
 * The GET /assets filters closest to a band. They are wider than the band: the list API has
 * no lower bound on the days left (31–60 also lists 0–30; «سارية» lists every unexpired
 * license), cannot leave out suspended or cancelled licenses from a date window, and filters
 * "expired" by date only. A `band` filter on GET /assets is requested from the backend.
 */
export function bandFilters(band: LicenseBand): { field: string; operator: "eq"; value: unknown }[] {
  const eq = (field: string, value: unknown) => ({ field, operator: "eq" as const, value });
  switch (band) {
    case "suspended":
    case "cancelled":
      return [eq("status", band)];
    case "expired":
      return [eq("expired", true)];
    case "d0_30":
      return [eq("expires_within", 30), eq("expired", false)];
    case "d31_60":
      return [eq("expires_within", 60), eq("expired", false)];
    case "d61_90":
      return [eq("expires_within", 90), eq("expired", false)];
    case "valid":
      return [eq("expired", false)];
  }
}
