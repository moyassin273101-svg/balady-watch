"use client";

import { ApiError, apiFetch, buildQuery, INVALID_INPUT_MESSAGE } from "./api";
import { attentionOf, byAttention, withRegion, type BranchRow, type BranchView, type RegionName } from "./branch-profile";
import { assetFilters } from "@/schemas/forms";
import type { AssetItem, AssetKindOut, BranchDetail, BranchOut, LicenseDashboard, RegionOut } from "@/types";

/**
 * The branches screens' reads:
 * - GET /branches/details: every branch in scope, closed ones too;
 * - GET /branches/{id}: one branch;
 * - region names by id: GET /regions (needs `regions:read`), else the regions GET /branches
 *   carries for the open branches;
 * - license counts per branch: GET /dashboard/licenses `by_branch`.
 */

export async function regionsById(): Promise<Map<number, RegionName>> {
  const names = new Map<number, RegionName>();
  const { data: branches } = await apiFetch<BranchOut[]>("/branches");
  for (const branch of branches) if (branch.region) names.set(branch.region.id, { code: branch.region.code, name: branch.region.name });
  try {
    const { data } = await apiFetch<RegionOut[]>("/regions");
    for (const region of data) names.set(region.id, { code: region.code, name: region.name });
  } catch (error) {
    // Only a missing regions:read (403) is expected: the open branches' regions are enough.
    // Anything else (network, 5xx, a contract error) is the screen's error.
    if (!(error instanceof ApiError && error.status === 403)) throw error;
  }
  return names;
}

export async function loadBranches(): Promise<BranchRow[]> {
  const [{ data: branches }, regions, { data: counts }] = await Promise.all([
    apiFetch<BranchDetail[]>("/branches/details?include_inactive=true"),
    regionsById(),
    apiFetch<LicenseDashboard>("/dashboard/licenses"),
  ]);
  const byBranch = new Map(counts.by_branch.map((group) => [group.branch_id, group]));
  return branches
    .map((branch) => {
      const group = byBranch.get(branch.id);
      // A closed branch is not counted by the dashboard API: its numbers are unknown, not 0.
      const open = branch.is_active;
      return { ...withRegion(branch, regions), licenses: open ? (group?.total ?? 0) : null, attention: open ? (group ? attentionOf(group.counts) : 0) : null };
    })
    .sort(byAttention);
}

export interface BranchPageData {
  branch: BranchView;
  licenses: AssetItem[];
  /** More licenses than the one page read (200). */
  partial: boolean;
  kinds: Map<string, string>;
}

async function kindLabels(): Promise<Map<string, string>> {
  const { data } = await apiFetch<AssetKindOut[]>("/asset-kinds");
  return new Map(data.map((kind) => [kind.key, kind.label_ar]));
}

/** One branch and its current licenses; null when it does not exist or is outside the caller's branches (404). */
export async function loadBranch(id: number): Promise<BranchPageData | null> {
  let branch: BranchDetail;
  try {
    branch = (await apiFetch<BranchDetail>(`/branches/${id}`)).data;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
  const query = assetFilters.safeParse({ branch_code: branch.code, limit: 200 });
  if (!query.success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  const [{ data: licenses, total }, regions, kinds] = await Promise.all([
    apiFetch<AssetItem[]>(`/assets${buildQuery(query.data)}`), regionsById(), kindLabels(),
  ]);
  return { branch: withRegion(branch, regions), licenses, kinds, partial: total !== null && total > licenses.length };
}
