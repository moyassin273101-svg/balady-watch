/**
 * Paging of the list endpoints (`limit` / `offset`, total in X-Total-Count).
 *
 * Refine always sends `currentPage: 1, pageSize: 10` to the data provider, also with
 * `pagination: { mode: "off" }`, so "off" has to be read from `mode`, never from a missing
 * page size: otherwise an unpaged list silently shows its first 10 rows.
 */

/** The largest `limit` the API accepts (api/cases.py). */
export const API_MAX_LIMIT = 200;

/** Rows per request of the lists that grow with «تحميل المزيد» (cases, my tasks). */
export const LIST_PAGE_SIZE = 50;

export interface PageRequest {
  currentPage?: number;
  pageSize?: number;
  mode?: "off" | "server" | "client";
}

/** `limit` and `offset` of one request. Unpaged ("off" or nothing given) = the API maximum. */
export function pageParams(pagination?: PageRequest): { limit: number; offset: number } {
  const page = pagination?.currentPage;
  const size = pagination?.pageSize;
  if (!pagination || pagination.mode === "off" || !page || !size || page < 1 || size < 1) {
    return { limit: API_MAX_LIMIT, offset: 0 };
  }
  const limit = Math.min(Math.floor(size), API_MAX_LIMIT);
  return { limit, offset: (Math.floor(page) - 1) * limit };
}

interface LoadedPage {
  data: readonly unknown[];
  total: number;
}

/** Rows loaded so far over all the pages. */
export function loadedCount(pages: readonly LoadedPage[]): number {
  return pages.reduce((sum, page) => sum + page.data.length, 0);
}

/** The page to ask for next, or undefined when every row is loaded (or the last page was empty). */
export function nextPage(pages: readonly LoadedPage[]): number | undefined {
  const last = pages.at(-1);
  if (!last || last.data.length === 0) return undefined;
  return loadedCount(pages) < last.total ? pages.length + 1 : undefined;
}

/** Rows of all pages in order, each id once (a row can move between two requests). */
export function mergePages<T extends { id?: string | number }>(pages: readonly { data: readonly T[] }[]): T[] {
  const seen = new Set<string | number>();
  const rows: T[] = [];
  for (const page of pages) {
    for (const row of page.data) {
      if (row.id !== undefined) {
        if (seen.has(row.id)) continue;
        seen.add(row.id);
      }
      rows.push(row);
    }
  }
  return rows;
}
