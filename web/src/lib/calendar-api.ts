/**
 * The month's licenses from GET /assets, the calendar's only data call.
 *
 * The API filters the upper end (`expires_within` / `expired`, see monthQuery) but has no
 * "expires from" date, and it sorts by expiry, soonest first. So the month is the END of
 * that list: one call (`limit=1`) reads the total (X-Total-Count), then pages of 200 (the
 * API's maximum) are read from the end backwards until a page starts before the month's
 * first day. A month never loads the licenses that expired long before it, past one page.
 * After MAX_PAGES the answer is marked partial and the screen says so (docs: needs backend).
 */
import { apiFetch } from "@/lib/api";
import { daysBetween } from "@/lib/datetime";
import { monthBounds, monthQuery, type CalendarFilters, type YearMonth } from "@/lib/calendar";
import type { AssetItem } from "@/types";

/** GET /assets `limit` maximum (openapi.json). */
export const PAGE_SIZE = 200;
/** At most this many pages (2000 licenses) for one month and filter. */
export const MAX_PAGES = 10;

export interface MonthData {
  items: AssetItem[];
  /** True when the page cap stopped before the month's first day. */
  partial: boolean;
}

type Page = { data: AssetItem[]; total: number | null };
export type PageReader = (params: URLSearchParams) => Promise<Page>;

const readPage: PageReader = async (params) => {
  const { data, total } = await apiFetch<AssetItem[]>(`/assets?${params.toString()}`);
  return { data, total };
};

function withPage(base: URLSearchParams, limit: number, offset: number): URLSearchParams {
  const params = new URLSearchParams(base);
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return params;
}

export async function loadMonth(
  ym: YearMonth,
  today: string,
  filters: CalendarFilters,
  read: PageReader = readPage,
): Promise<MonthData> {
  const base = monthQuery(ym, today, filters);
  const { first } = monthBounds(ym);
  const head = await read(withPage(base, 1, 0));
  let end = head.total ?? head.data.length;
  const pages: AssetItem[][] = [];
  let partial = false;
  while (end > 0) {
    if (pages.length === MAX_PAGES) {
      partial = true;
      break;
    }
    const limit = Math.min(PAGE_SIZE, end);
    const page = await read(withPage(base, limit, end - limit));
    pages.unshift(page.data);
    end -= limit;
    if (page.data.length === 0 || (daysBetween(first, page.data[0].expiry_date) ?? -1) < 0) break;
  }
  return { items: pages.flat(), partial };
}
