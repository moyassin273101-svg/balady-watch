import type { BaseRecord, CrudFilter, DataProvider, GetListResponse } from "@refinedev/core";

import { API_BASE, ApiError, apiFetch, buildQuery, INVALID_INPUT_MESSAGE } from "@/lib/api";
import { pageParams, type PageRequest } from "@/lib/paging";
import { assetFilters, caseFilters } from "@/schemas/forms";
import type { AssetItem, BranchOut, CaseDetail, CaseItem, MyTaskOut } from "@/types";

/** The filters as the contract allows them; a value outside its limits sends nothing. */
function checkedFilters<T>(schema: { safeParse: (value: unknown) => { success: boolean; data?: T } }, value: unknown): T {
  const parsed = schema.safeParse(value);
  if (!parsed.success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  return parsed.data as T;
}

function filterValue(filters: CrudFilter[] | undefined, field: string): unknown {
  for (const filter of filters ?? []) {
    if (!("field" in filter)) continue;
    if (filter.field === field) return filter.value;
  }
  return undefined;
}

async function listAssets(filters: CrudFilter[] | undefined, pagination?: PageRequest) {
  const { limit, offset } = pageParams(pagination);
  const query = buildQuery(
    checkedFilters(assetFilters, {
      kind: filterValue(filters, "kind"),
      branch_code: filterValue(filters, "branch_code"),
      region: filterValue(filters, "region"),
      band: filterValue(filters, "band"),
      status: filterValue(filters, "status"),
      expires_within: filterValue(filters, "expires_within"),
      expired: filterValue(filters, "expired"),
      include_archived: filterValue(filters, "include_archived"),
      q: filterValue(filters, "q"),
      limit,
      offset,
    }),
  );
  const { data, total } = await apiFetch<AssetItem[]>(`/assets${query}`);
  return { data, total: total ?? data.length };
}

async function listCases(filters: CrudFilter[] | undefined, pagination?: PageRequest) {
  const { limit, offset } = pageParams(pagination);
  const state = filterValue(filters, "state");
  const query = buildQuery(
    checkedFilters(caseFilters, {
      state: state === undefined || Array.isArray(state) ? state : [state],
      branch_code: filterValue(filters, "branch_code"),
      region: filterValue(filters, "region"),
      asset_kind: filterValue(filters, "asset_kind"),
      assignee_id: filterValue(filters, "assignee_id"),
      overdue: filterValue(filters, "overdue"),
      limit,
      offset,
    }),
  );
  const { data, total } = await apiFetch<CaseItem[]>(`/cases${query}`);
  return { data, total: total ?? data.length };
}

/** GET /me/tasks: the caller's open tasks, overdue first then nearest due date. */
async function listMyTasks(pagination?: PageRequest) {
  const { limit, offset } = pageParams(pagination);
  const { data, total } = await apiFetch<MyTaskOut[]>(`/me/tasks${buildQuery({ limit, offset })}`);
  return { data, total: total ?? data.length };
}

/**
 * Refine data provider that calls the real API for contract-backed resources
 * (`assets`, `cases`, `branches`, `tasks` = GET /me/tasks, dashboard summary).
 * Writes (task completion, decisions, evidence) go through lib/human-tasks.ts, not Refine.
 */
export const dataProvider: DataProvider = {
  getApiUrl: () => API_BASE,

  getList: async <TData extends BaseRecord = BaseRecord>({
    resource,
    filters,
    pagination,
  }: {
    resource: string;
    filters?: CrudFilter[];
    pagination?: PageRequest;
  }) => {
    let result: { data: unknown[]; total: number };
    switch (resource) {
      case "assets":
        result = await listAssets(filters, pagination);
        break;
      case "cases":
        result = await listCases(filters, pagination);
        break;
      case "branches": {
        const { data } = await apiFetch<BranchOut[]>("/branches");
        result = { data, total: data.length };
        break;
      }
      case "tasks":
        result = await listMyTasks(pagination);
        break;
      default:
        throw new Error(`Unknown resource: ${resource}`);
    }
    return result as GetListResponse<TData>;
  },

  getOne: async ({ resource, id }) => {
    if (resource === "cases") {
      const { data } = await apiFetch<CaseDetail>(`/cases/${id}`);
      return { data: data as never };
    }
    throw new Error(`getOne is not supported for ${resource}`);
  },

  create: async () => {
    throw new Error("create is not supported");
  },

  update: async () => {
    throw new Error("update is not supported");
  },

  deleteOne: async () => {
    throw new Error("deleteOne is not supported");
  },

  custom: async <TData,>({ url, method = "get" }: { url: string; method?: string }) => {
    const { data } = await apiFetch<TData>(url, { method: method.toUpperCase() });
    return { data };
  },
};
