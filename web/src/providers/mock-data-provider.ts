import type { BaseRecord, CrudFilter, DataProvider, GetListResponse } from "@refinedev/core";

import { buildMockDb, type MockDb } from "@/mocks/data";

/**
 * In-memory Refine data provider over the mock data. It keeps the Refine data-hook
 * surface (useList/useUpdate/...) so pages switch to the real API by swapping providers.
 */
type ResourceName = keyof MockDb;

let db: MockDb | null = null;
function getDb(): MockDb {
  db ??= buildMockDb();
  return db;
}

function table(resource: string): BaseRecord[] {
  const t = getDb()[resource as ResourceName];
  if (!t) throw new Error(`Unknown mock resource: ${resource}`);
  return t as unknown as BaseRecord[];
}

function matches(row: BaseRecord, filters: CrudFilter[] | undefined): boolean {
  return (filters ?? []).every((f) => {
    if (!("field" in f)) return true;
    const value = row[f.field];
    switch (f.operator) {
      case "eq":
        return value === f.value;
      case "ne":
        return value !== f.value;
      case "in":
        return Array.isArray(f.value) && f.value.includes(value);
      default:
        return true;
    }
  });
}

export const mockDataProvider: DataProvider = {
  getApiUrl: () => process.env.NEXT_PUBLIC_API_URL ?? "",

  getList: async <TData extends BaseRecord = BaseRecord>({ resource, filters }: { resource: string; filters?: CrudFilter[] }) => {
    const data = table(resource).filter((row) => matches(row, filters));
    return { data, total: data.length } as GetListResponse<TData>;
  },

  getOne: async ({ resource, id }) => {
    const row = table(resource).find((r) => String(r.id) === String(id));
    if (!row) throw new Error(`Not found: ${resource}/${id}`);
    return { data: row as never };
  },

  update: async ({ resource, id, variables }) => {
    const rows = table(resource);
    const index = rows.findIndex((r) => String(r.id) === String(id));
    if (index === -1) throw new Error(`Not found: ${resource}/${id}`);
    rows[index] = { ...rows[index], ...(variables as object) };
    return { data: rows[index] as never };
  },

  create: async () => {
    throw new Error("create is not supported by the mock data provider");
  },

  deleteOne: async () => {
    throw new Error("deleteOne is not supported by the mock data provider");
  },
};
