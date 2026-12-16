import { bandOf } from "@/lib/license-dashboard";
import type { AssetItem, BandCounts, BranchDetail, MeOut } from "@/types";

/**
 * The branches screens over the backend's branches API (GET /branches/details and
 * GET /branches/{id}). A branch is the generated `BranchDetail` plus its region's code and
 * name (the API gives only `region_id`; the names come from GET /regions or GET /branches).
 */
export const BRANCH_STATUSES = ["active", "inactive"] as const;
export type BranchStatus = (typeof BRANCH_STATUSES)[number];

export interface RegionName {
  code: string;
  name: string;
}

export interface BranchView extends BranchDetail {
  region: RegionName | null;
}

export interface BranchRow extends BranchView {
  /** Current licenses (active branches only: the dashboard API counts nothing for a closed one). */
  licenses: number | null;
  /** Licenses expired, suspended, cancelled or ending within 30 days. */
  attention: number | null;
}

export function statusOf(branch: Pick<BranchDetail, "is_active">): BranchStatus {
  return branch.is_active ? "active" : "inactive";
}

export function withRegion(branch: BranchDetail, regions: ReadonlyMap<number, RegionName>): BranchView {
  return { ...branch, region: branch.region_id === null ? null : (regions.get(branch.region_id) ?? null) };
}

/** The master sheet's descriptive fields, in the order the branch page shows them. */
export const MASTER_FIELDS = [
  "opening_date", "cr_number", "license_class", "licensed_area", "contract_area", "signboard_size", "showroom_status",
] as const;
export type MasterField = (typeof MASTER_FIELDS)[number];

/** One master-sheet field, or null when the sheet left it empty. */
export function masterField(branch: Pick<BranchDetail, "attributes">, field: MasterField): string | null {
  const value = branch.attributes?.[field]?.trim();
  return value ? value : null;
}

/** True when none of the master-sheet fields is known. */
export function noMasterData(branch: Pick<BranchDetail, "attributes">): boolean {
  return MASTER_FIELDS.every((field) => masterField(branch, field) === null);
}

export function needsAttention(license: Pick<AssetItem, "status" | "days_left">): boolean {
  const band = bandOf(license);
  return band === "expired" || band === "suspended" || band === "cancelled" || band === "d0_30";
}

/** The licenses needing attention among a branch's band counts (the dashboard API's). */
export function attentionOf(counts: BandCounts): number {
  return counts.expired + counts.suspended + counts.cancelled + counts.d0_30;
}

export interface BranchFilters {
  q: string;
  region: string;
  city: string;
  status: BranchStatus | "";
}

export const NO_BRANCH_FILTERS: BranchFilters = { q: "", region: "", city: "", status: "" };

export function matchesBranch(branch: BranchView, filters: BranchFilters): boolean {
  if (filters.region && branch.region?.code !== filters.region) return false;
  if (filters.city && branch.city !== filters.city) return false;
  if (filters.status && statusOf(branch) !== filters.status) return false;
  const q = filters.q.trim().toLowerCase();
  if (!q) return true;
  return [branch.code, branch.name, branch.city ?? "", branch.municipality ?? "", branch.region?.name ?? ""]
    .some((field) => field.toLowerCase().includes(q));
}

/** The filter choices: cities and regions present in the list, sorted by name. */
export function branchChoices(branches: readonly BranchView[]): { cities: string[]; regions: RegionName[] } {
  const cities = [...new Set(branches.map((b) => b.city).filter((c): c is string => Boolean(c)))].sort((a, b) => a.localeCompare(b, "ar"));
  const regions = new Map<string, string>();
  for (const b of branches) if (b.region) regions.set(b.region.code, b.region.name);
  return {
    cities,
    regions: [...regions].map(([code, name]) => ({ code, name })).sort((a, b) => a.name.localeCompare(b.name, "ar")),
  };
}

/** Open branches first, then those needing attention, then by code. */
export function byAttention(a: BranchRow, b: BranchRow): number {
  return Number(b.is_active) - Number(a.is_active) || (b.attention ?? 0) - (a.attention ?? 0) || a.code.localeCompare(b.code);
}

/**
 * Who and what scope a load answers for: a reload key carries it, so a new sign-in or a
 * changed grant never shows the previous answer.
 */
export function scopeKey(user: Pick<MeOut, "id" | "roles" | "permissions"> | null | undefined): string {
  if (!user) return "";
  const grants = user.roles.map((grant) => `${grant.role}/${grant.scope_type}/${grant.scope_code ?? ""}/${grant.orphaned}`).sort();
  return JSON.stringify([user.id, grants, [...user.permissions].sort()]);
}
