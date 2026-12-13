"use client";

import { useInfiniteList, type BaseRecord, type CrudFilter, type HttpError } from "@refinedev/core";
import { useMemo } from "react";

import { LIST_PAGE_SIZE, mergePages, nextPage } from "@/lib/paging";

/**
 * A list that grows with «تحميل المزيد»: pages of LIST_PAGE_SIZE rows through the API's
 * `limit` / `offset`, with the real total (X-Total-Count) beside the rows loaded so far.
 * Changing the filters starts again from the first page.
 */
export function usePagedList<T extends BaseRecord>(resource: string, filters?: CrudFilter[]) {
  const { query } = useInfiniteList<T, HttpError>({
    resource,
    filters,
    pagination: { pageSize: LIST_PAGE_SIZE },
    queryOptions: { getNextPageParam: (_last, pages) => nextPage(pages) },
  });
  const pages = query.data?.pages;
  const rows = useMemo(() => mergePages<T>(pages ?? []), [pages]);
  const total = pages?.at(-1)?.total ?? rows.length;
  return {
    query,
    rows,
    /** All rows matching the filters on the server, loaded or not. */
    total: Math.max(total, rows.length),
    hasMore: Boolean(query.hasNextPage),
    loadingMore: query.isFetchingNextPage,
    loadMore: (): void => void query.fetchNextPage(),
  };
}
