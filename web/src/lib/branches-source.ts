"use client";

import { ApiError, apiFetch, buildQuery, INVALID_INPUT_MESSAGE } from "./api";
import { needsAttention, type BranchProfile, type BranchRow } from "./branch-profile";
import { allLicenses, kindLabels, regionNames } from "./scope-reads";
import { assetFilters } from "@/schemas/forms";
import type { AssetItem, BranchOut } from "@/types";

/**
 * INTERIM source of the branches screens: the branches API with the master-sheet fields
 * (feat/backend-branches) is not merged. Today GET /branches gives code, name, city and
 * municipality; the region comes from the branch's licenses (GET /assets carries
 * region_code); every branch is active (no deactivation yet) and the master-sheet fields are
 * empty. When the API merges, this file is replaced; the screens keep their types.
 */

function profileOf(branch: BranchOut, licenses: AssetItem[], names: Map<string, string>): BranchProfile {
  const region = licenses.find((license) => license.region_code)?.region_code ?? null;
  return {
    id: branch.id, code: branch.code, name: branch.name, city: branch.city, municipality: branch.municipality,
    region_code: region, region_name: region ? (names.get(region) ?? region) : null,
    status: "active", opened_on: null, cr_number: null, areas: [], signboard_size: null, showroom_status: null,
  };
}

function byBranch(rows: AssetItem[]): Map<string, AssetItem[]> {
  const map = new Map<string, AssetItem[]>();
  for (const row of rows) map.set(row.branch_code, [...(map.get(row.branch_code) ?? []), row]);
  return map;
}

export interface BranchList {
  rows: BranchRow[];
  /** The license counts stopped at the interim cap. */
  partial: boolean;
}

export async function loadBranches(): Promise<BranchList> {
  const [{ data: branches }, licenses, names] = await Promise.all([apiFetch<BranchOut[]>("/branches"), allLicenses(), regionNames()]);
  const grouped = byBranch(licenses.rows);
  const rows = branches.map((branch) => {
    const own = grouped.get(branch.code) ?? [];
    return { ...profileOf(branch, own, names), licenses: own.length, attention: own.filter(needsAttention).length };
  });
  return { rows: rows.sort((a, b) => b.attention - a.attention || a.code.localeCompare(b.code)), partial: licenses.partial };
}

export interface BranchDetail {
  branch: BranchProfile;
  licenses: AssetItem[];
  /** More licenses than the one page read (200). */
  partial: boolean;
  kinds: Map<string, string>;
}

/** One branch and its current licenses; null when it is not in the caller's branches. */
export async function loadBranch(code: string): Promise<BranchDetail | null> {
  const query = assetFilters.safeParse({ branch_code: code, limit: 200 });
  if (!query.success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  const [{ data: branches }, { data: licenses, total }, names, kinds] = await Promise.all([
    apiFetch<BranchOut[]>("/branches"), apiFetch<AssetItem[]>(`/assets${buildQuery(query.data)}`), regionNames(), kindLabels(),
  ]);
  const branch = branches.find((item) => item.code === code);
  const partial = total !== null && total > licenses.length;
  return branch ? { branch: profileOf(branch, licenses, names), licenses, kinds, partial } : null;
}
