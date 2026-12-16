"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { isBand, regionParam, type LicenseBand } from "@/lib/license-dashboard";

/**
 * The filter a dashboard card or region bar opened the list with (`?band=&region=`), sent as
 * GET /assets `band` and `region` (`-`: branches without a region): the server applies the
 * dashboard's own band rule, so the list's total is the card's count. Values the API would
 * refuse are ignored.
 */
export function useDashboardFilter() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const askedBand = params.get("band");
  const band: LicenseBand | null = isBand(askedBand) ? askedBand : null;
  const region = regionParam(params.get("region"));
  const filters = [
    ...(band ? [{ field: "band", operator: "eq" as const, value: band }] : []),
    ...(region ? [{ field: "region", operator: "eq" as const, value: region }] : []),
  ];
  return { band, region, filters, clear: () => router.replace(pathname) };
}
