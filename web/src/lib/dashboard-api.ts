"use client";

import { apiFetch } from "./api";
import { ACTIONS_PAGE_SIZE, byUrgency, dashboardQuery } from "./license-dashboard";
import type { ActionPage, CountsGroup, LicenseDashboard } from "@/types";

export interface DashboardData {
  dashboard: LicenseDashboard;
  /**
   * Every region of the user's scope, to pick from. With a region chosen the counts answer
   * holds that region only, so the regions come from a second answer without the filter.
   */
  regions: CountsGroup[];
}

const sorted = (groups: CountsGroup[]): CountsGroup[] => [...groups].sort(byUrgency);

/** GET /dashboard/licenses for the region (and once more without it, for the region list). */
export async function loadDashboard(region: string | null): Promise<DashboardData> {
  const read = (code: string | null) => apiFetch<LicenseDashboard>(`/dashboard/licenses${dashboardQuery(code)}`).then((answer) => answer.data);
  const [dashboard, everywhere] = await Promise.all([read(region), region ? read(null) : null]);
  return {
    dashboard: { ...dashboard, by_kind: sorted(dashboard.by_kind) },
    regions: sorted((everywhere ?? dashboard).by_region),
  };
}

/** One page (from 1) of GET /dashboard/actions: ranked and paged by the server. */
export async function loadActions(region: string | null, page: number): Promise<ActionPage> {
  const offset = (page - 1) * ACTIONS_PAGE_SIZE;
  const answer = await apiFetch<ActionPage>(`/dashboard/actions${dashboardQuery(region, { limit: ACTIONS_PAGE_SIZE, offset })}`);
  return answer.data;
}
