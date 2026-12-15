"use client";

import { ApiError, apiFetch, buildQuery, INVALID_INPUT_MESSAGE } from "./api";
import { assetFilters } from "@/schemas/forms";
import type { AssetItem, AssetKindOut, RegionOut } from "@/types";

/**
 * Reads over the caller's whole scope that screens without a summary API share (the
 * dashboard and the branches list, until their backend routes merge).
 */

const PAGE = 200;
const MAX_PAGES = 10;

/** Every current license in scope, up to the cap; `partial` when there were more. */
export async function allLicenses(): Promise<{ rows: AssetItem[]; partial: boolean }> {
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
export async function regionNames(): Promise<Map<string, string>> {
  try {
    const { data } = await apiFetch<RegionOut[]>("/regions");
    return new Map(data.map((region) => [region.code, region.name]));
  } catch {
    return new Map();
  }
}

export async function kindLabels(): Promise<Map<string, string>> {
  const { data } = await apiFetch<AssetKindOut[]>("/asset-kinds");
  return new Map(data.map((kind) => [kind.key, kind.label_ar]));
}
