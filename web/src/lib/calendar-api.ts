/**
 * The month's licenses from GET /assets, the calendar's only data call.
 *
 * The month is asked for directly (`expires_from` / `expires_to`, see monthQuery), so every
 * row the API returns belongs to it. Pages of 200 (the API's maximum) are read from the
 * start until the total (X-Total-Count) is reached or a page comes back short. The rows keep
 * the order the contract writes (`expiry_date`, then `id`): nothing is re-sorted here.
 */
import { apiFetch } from "@/lib/api";
import { monthQuery, type CalendarFilters, type YearMonth } from "@/lib/calendar";
import type { AssetItem } from "@/types";

/** GET /assets `limit` maximum (openapi.json). */
export const PAGE_SIZE = 200;

type Page = { data: AssetItem[]; total: number | null };
export type PageReader = (params: URLSearchParams) => Promise<Page>;

const readPage: PageReader = async (params) => {
  const { data, total } = await apiFetch<AssetItem[]>(`/assets?${params.toString()}`);
  return { data, total };
};

export async function loadMonth(
  ym: YearMonth,
  filters: CalendarFilters,
  read: PageReader = readPage,
): Promise<AssetItem[]> {
  const base = monthQuery(ym, filters);
  const items: AssetItem[] = [];
  for (;;) {
    const params = new URLSearchParams(base);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(items.length));
    const page = await read(params);
    items.push(...page.data);
    if (page.data.length < PAGE_SIZE || items.length >= (page.total ?? items.length)) return items;
  }
}
