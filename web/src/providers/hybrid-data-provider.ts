import type { BaseRecord, CrudFilter, DataProvider, GetListResponse } from "@refinedev/core";

import { API_URL, apiFetch, buildQuery } from "@/lib/api";
import { buildMockTasks } from "@/mocks/data";
import type { AssetItem, BranchOut, CaseDetail, CaseItem, MyTask } from "@/types";

/** How many rows the API returns for screens that draw a full board (kanban). */
const BOARD_LIMIT = 200;

/** One in-memory "my tasks" table so mock updates survive re-renders until reload. */
let mockTasks: MyTask[] | null = null;
function tasksDb(): MyTask[] {
  mockTasks ??= buildMockTasks();
  return mockTasks;
}

function filterValue(filters: CrudFilter[] | undefined, field: string): unknown {
  for (const filter of filters ?? []) {
    if (!("field" in filter)) continue;
    if (filter.field === field) return filter.value;
  }
  return undefined;
}

function pageParams(pagination?: { currentPage?: number; pageSize?: number }): { limit: number; offset: number } {
  if (!pagination?.currentPage || !pagination?.pageSize) {
    return { limit: BOARD_LIMIT, offset: 0 };
  }
  return {
    limit: pagination.pageSize,
    offset: (pagination.currentPage - 1) * pagination.pageSize,
  };
}

async function listAssets(filters: CrudFilter[] | undefined, pagination?: { currentPage?: number; pageSize?: number }) {
  const { limit, offset } = pageParams(pagination);
  const query = buildQuery({
    kind: filterValue(filters, "kind"),
    branch_code: filterValue(filters, "branch_code"),
    region: filterValue(filters, "region"),
    status: filterValue(filters, "status"),
    expires_within: filterValue(filters, "expires_within"),
    expired: filterValue(filters, "expired"),
    q: filterValue(filters, "q"),
    limit,
    offset,
  });
  const { data, total } = await apiFetch<AssetItem[]>(`/assets${query}`);
  return { data, total: total ?? data.length };
}

async function listCases(filters: CrudFilter[] | undefined, pagination?: { currentPage?: number; pageSize?: number }) {
  const { limit, offset } = pageParams(pagination);
  const query = buildQuery({
    state: filterValue(filters, "state"),
    branch_code: filterValue(filters, "branch_code"),
    region: filterValue(filters, "region"),
    asset_kind: filterValue(filters, "asset_kind"),
    assignee_id: filterValue(filters, "assignee_id"),
    overdue: filterValue(filters, "overdue"),
    limit,
    offset,
  });
  const { data, total } = await apiFetch<CaseItem[]>(`/cases${query}`);
  return { data, total: total ?? data.length };
}

/**
 * Refine data provider that calls the real API for contract-backed resources
 * (`assets`, `cases`, `branches`, dashboard summary) and keeps `tasks` on mock data
 * until `GET /me/tasks` exists.
 */
export const dataProvider: DataProvider = {
  getApiUrl: () => API_URL,

  getList: async <TData extends BaseRecord = BaseRecord>({
    resource,
    filters,
    pagination,
  }: {
    resource: string;
    filters?: CrudFilter[];
    pagination?: { currentPage?: number; pageSize?: number };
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
      case "tasks": {
        const data = tasksDb();
        result = { data, total: data.length };
        break;
      }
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
    if (resource === "tasks") {
      const row = tasksDb().find((task) => String(task.id) === String(id));
      if (!row) throw new Error(`Not found: ${resource}/${id}`);
      return { data: row as never };
    }
    throw new Error(`getOne is not supported for ${resource}`);
  },

  create: async () => {
    throw new Error("create is not supported");
  },

  update: async ({ resource, id, variables }) => {
    if (resource === "tasks") {
      const row = tasksDb().find((task) => String(task.id) === String(id));
      if (!row) throw new Error(`Not found: ${resource}/${id}`);
      Object.assign(row, variables as object);
      return { data: row as never };
    }
    throw new Error(`update is not supported for ${resource}`);
  },

  deleteOne: async () => {
    throw new Error("deleteOne is not supported");
  },

  custom: async <TData,>({ url, method = "get" }: { url: string; method?: string }) => {
    const { data } = await apiFetch<TData>(url, { method: method.toUpperCase() });
    return { data };
  },
};
