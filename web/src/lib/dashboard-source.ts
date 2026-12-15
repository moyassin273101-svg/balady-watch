"use client";

import { ApiError, apiFetch, buildQuery, INVALID_INPUT_MESSAGE } from "./api";
import { assetFilters } from "@/schemas/forms";
import type { AssetItem, AssetKindOut, DashboardSummary, GrantOut, RegionOut } from "@/types";

import {
  bandOf, byUrgency, emptyCounts, LICENSE_BANDS, type ActionItem, type ActionPage, type ActionReason,
  type BandCounts, type CountsGroup, type DashboardScope, type LicenseDashboard,
} from "./license-dashboard";

/**
 * INTERIM source of the license dashboard: the planned API (one call for the counts, one
 * for the action list) is not merged yet, so the same shapes are computed here from routes
 * that exist: GET /dashboard/summary (as_of, cases), GET /assets (every current license in
 * scope, pages of 200, at most 2000), GET /asset-kinds and GET /regions (labels).
 * When the backend's routes merge, this file is replaced by two calls; nothing else changes.
 */

const PAGE = 200;
const MAX_PAGES = 10;

/** Every current license in scope, up to the cap; `partial` when there were more. */
async function allLicenses(): Promise<{ rows: AssetItem[]; partial: boolean }> {
  const rows: AssetItem[] = [];
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const query = assetFilters.safeParse({ limit: PAGE, offset: page * PAGE });
    if (!query.success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
    const { data, total } = await apiFetch<AssetItem[]>(`/assets${buildQuery(query.data)}`);
    rows.push(...data);
    if (data.length < PAGE) return { rows, partial: false };
    if (total !== null && rows.length >= total) return { rows, partial: false };
  }
  return { rows, partial: true };
}

/** Region names need `regions:read`; without it the codes are shown. */
async function regionNames(): Promise<Map<string, string>> {
  try {
    const { data } = await apiFetch<RegionOut[]>("/regions");
    return new Map(data.map((region) => [region.code, region.name]));
  } catch {
    return new Map();
  }
}

async function kindLabels(): Promise<Map<string, string>> {
  const { data } = await apiFetch<AssetKindOut[]>("/asset-kinds");
  return new Map(data.map((kind) => [kind.key, kind.label_ar]));
}

function grouped(rows: AssetItem[], keyOf: (row: AssetItem) => string, labelOf: (key: string) => string): CountsGroup[] {
  const groups = new Map<string, BandCounts>();
  for (const row of rows) {
    const key = keyOf(row);
    const counts = groups.get(key) ?? emptyCounts();
    counts[bandOf(row)] += 1;
    groups.set(key, counts);
  }
  return [...groups].map(([key, counts]) => ({ key, label: labelOf(key), counts, total: sum(counts) })).sort(byUrgency);
}

function sum(counts: BandCounts): number {
  return LICENSE_BANDS.reduce((total, band) => total + counts[band], 0);
}

/** The group key of branches without a region (never sent to the API as a region). */
export const NO_REGION = "-";

function scopeOf(grants: readonly GrantOut[], region: string | null, names: Map<string, string>, branches: number): DashboardScope {
  if (region) return { all: false, regions: [{ code: region, name: names.get(region) ?? region }], branches };
  const all = grants.some((grant) => grant.scope_type === "global" && !grant.orphaned);
  const codes = [...new Set(grants.filter((grant) => grant.scope_type === "region" && grant.scope_code).map((grant) => grant.scope_code as string))];
  return { all, regions: all ? [] : codes.map((code) => ({ code, name: names.get(code) ?? code })), branches };
}

export interface DashboardData {
  dashboard: LicenseDashboard;
  /** Every action, ranked; the page shows them in pages (the API will page on the server). */
  actions: ActionItem[];
  /** The interim source stopped at its cap: the numbers cover only part of the scope. */
  partial: boolean;
}

/** `noRegion` names the group of branches that have no region. */
export async function loadDashboard(grants: readonly GrantOut[], region: string | null, noRegion: string): Promise<DashboardData> {
  const [summary, loaded, names, kinds] = await Promise.all([
    apiFetch<DashboardSummary>("/dashboard/summary").then((answer) => answer.data),
    allLicenses(),
    regionNames(),
    kindLabels(),
  ]);
  names.set(NO_REGION, noRegion);
  const all = loaded.rows;
  const rows = region ? all.filter((row) => (row.region_code ?? NO_REGION) === region) : all;
  const totals = emptyCounts();
  for (const row of rows) totals[bandOf(row)] += 1;
  const dashboard: LicenseDashboard = {
    as_of: summary.generated_at,
    scope: scopeOf(grants, region, names, new Set(rows.map((row) => row.branch_id)).size),
    totals,
    total: rows.length,
    by_region: grouped(all, (row) => row.region_code ?? NO_REGION, (code) => names.get(code) ?? code),
    by_kind: grouped(rows, (row) => row.kind, (key) => kinds.get(key) ?? key),
    cases: { active: summary.cases_active, overdue_tasks: summary.tasks_overdue, escalated: summary.cases_by_state.escalated ?? 0 },
  };
  return { dashboard, actions: rankedActions(rows, kinds), partial: loaded.partial };
}

const REASON_ORDER: Record<ActionReason, number> = { expired_no_case: 0, expiring_no_case: 1, suspended: 2, cancelled: 3, expired_in_case: 4 };

function reasonOf(row: AssetItem): ActionReason | null {
  const band = bandOf(row);
  if (band === "suspended" || band === "cancelled") return band;
  if (band === "expired") return row.open_case_id === null ? "expired_no_case" : "expired_in_case";
  if (band === "d0_30" && row.open_case_id === null) return "expiring_no_case";
  return null;
}

/** What needs a person: reason first, then the fewest days left. */
export function rankedActions(rows: AssetItem[], kinds: Map<string, string>): ActionItem[] {
  const items: ActionItem[] = [];
  for (const row of rows) {
    const reason = reasonOf(row);
    if (!reason) continue;
    items.push({
      reason, asset_id: row.id, kind: row.kind, kind_label: kinds.get(row.kind) ?? row.kind, number: row.number,
      branch_code: row.branch_code, branch_name: row.branch_name, days_left: row.days_left, case_id: row.open_case_id,
    });
  }
  return items.sort((a, b) => REASON_ORDER[a.reason] - REASON_ORDER[b.reason] || a.days_left - b.days_left || a.asset_id - b.asset_id);
}

export const ACTIONS_PAGE_SIZE = 10;

export function actionPage(actions: ActionItem[], page: number): ActionPage {
  const start = (page - 1) * ACTIONS_PAGE_SIZE;
  return { items: actions.slice(start, start + ACTIONS_PAGE_SIZE), total: actions.length };
}
