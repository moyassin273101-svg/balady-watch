import { bandOf } from "@/lib/license-dashboard";
import type { AssetItem } from "@/types";

/**
 * A branch as the planned branches API (feat/backend-branches, with the master-sheet import)
 * describes it. Until it merges, `branches-source.ts` fills what today's routes know and
 * leaves the master-sheet fields empty; align the names here with openapi.json when it lands.
 */
export const BRANCH_STATUSES = ["active", "inactive"] as const;
export type BranchStatus = (typeof BRANCH_STATUSES)[number];

export interface BranchArea {
  /** As the master sheet names it, e.g. «مساحة المعرض». */
  label: string;
  square_meters: number;
}

export interface BranchProfile {
  id: number;
  code: string;
  name: string;
  city: string | null;
  municipality: string | null;
  region_code: string | null;
  region_name: string | null;
  status: BranchStatus;
  /** YYYY-MM-DD */
  opened_on: string | null;
  cr_number: string | null;
  areas: BranchArea[];
  /** As written in the master sheet, e.g. "12 × 2 م". */
  signboard_size: string | null;
  showroom_status: string | null;
}

export interface BranchRow extends BranchProfile {
  licenses: number;
  /** Licenses expired, suspended, cancelled or ending within 30 days. */
  attention: number;
}

/** True when none of the master-sheet fields is known yet. */
export function noMasterData(branch: BranchProfile): boolean {
  return branch.opened_on === null && branch.cr_number === null && branch.areas.length === 0
    && branch.signboard_size === null && branch.showroom_status === null;
}

export function needsAttention(license: Pick<AssetItem, "status" | "days_left">): boolean {
  const band = bandOf(license);
  return band === "expired" || band === "suspended" || band === "cancelled" || band === "d0_30";
}

export interface BranchFilters {
  q: string;
  region: string;
  city: string;
  status: BranchStatus | "";
}

export const NO_BRANCH_FILTERS: BranchFilters = { q: "", region: "", city: "", status: "" };

export function matchesBranch(branch: BranchProfile, filters: BranchFilters): boolean {
  if (filters.region && branch.region_code !== filters.region) return false;
  if (filters.city && branch.city !== filters.city) return false;
  if (filters.status && branch.status !== filters.status) return false;
  const q = filters.q.trim().toLowerCase();
  if (!q) return true;
  return [branch.code, branch.name, branch.city ?? "", branch.municipality ?? "", branch.region_name ?? ""]
    .some((field) => field.toLowerCase().includes(q));
}

/** The filter choices: cities and regions present in the list, sorted by name. */
export function branchChoices(branches: readonly BranchProfile[]): { cities: string[]; regions: { code: string; name: string }[] } {
  const cities = [...new Set(branches.map((b) => b.city).filter((c): c is string => Boolean(c)))].sort((a, b) => a.localeCompare(b, "ar"));
  const regions = new Map<string, string>();
  for (const b of branches) if (b.region_code) regions.set(b.region_code, b.region_name ?? b.region_code);
  return {
    cities,
    regions: [...regions].map(([code, name]) => ({ code, name })).sort((a, b) => a.name.localeCompare(b.name, "ar")),
  };
}

/**
 * A branch code the API could hold (`branch_code`: at most 64 characters; codes have no
 * character rule, so Arabic, spaces and dots pass). Refused: empty, edge spaces, control
 * characters and the URL's own separators.
 */
export const BRANCH_CODE = /^(?! )[^/?#%\u0000-\u001f]{1,64}(?<! )$/;
