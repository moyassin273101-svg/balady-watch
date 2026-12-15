"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { bandFilters, isBand, type LicenseBand } from "@/lib/license-dashboard";

const REGION = /^[A-Za-z0-9_][A-Za-z0-9_-]{0,31}$/;

/**
 * The filter a dashboard card or region bar opened the list with (`?band=&region=`), as
 * GET /assets filters, and a way to drop it. Values that are not a known band or a plain
 * region code are ignored.
 */
export function useDashboardFilter() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const askedBand = params.get("band");
  const askedRegion = params.get("region");
  const band: LicenseBand | null = isBand(askedBand) ? askedBand : null;
  const region = askedRegion && REGION.test(askedRegion) ? askedRegion : null;
  const filters = [
    ...(band ? bandFilters(band) : []),
    ...(region ? [{ field: "region", operator: "eq" as const, value: region }] : []),
  ];
  return { band, region, filters, clear: () => router.replace(pathname) };
}
