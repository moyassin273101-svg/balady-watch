"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { bandHref, CARD_GRID_ORDER, percentOf } from "@/lib/license-dashboard";
import type { BandCounts } from "@/types";

import { BAND_STYLE, PANEL } from "./band-style";

/**
 * Eight cards, four to a row, the most urgent first: a 36×4 line in the band's colour, the
 * count (32 Bold, the band's colour), the band's name (14 muted) and its share; each links to
 * the list with the same band and region (same total).
 */
export function StatusCards({ totals, total, region }: { totals: BandCounts; total: number; region: string | null }) {
  const t = useTranslate();
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      {CARD_GRID_ORDER.map((band) => (
        <Link
          key={band}
          href={bandHref(band, region)}
          className={`${PANEL} p-5 transition-shadow hover:shadow-md focus-visible:outline-2 focus-visible:outline-brand`}
        >
          <span className={`block h-1 w-9 rounded-full ${BAND_STYLE[band].strip}`} aria-hidden />
          <p className={`mt-4 text-[32px] font-bold leading-none tabular-nums ${BAND_STYLE[band].number}`}>{totals[band]}</p>
          <p className="mt-2 text-sm text-muted">{t(`licenseDashboard.bands.${band}`)}</p>
          <p className="mt-1 text-xs text-muted tabular-nums">{t("licenseDashboard.ofTotal", { percent: percentOf(totals[band], total) })}</p>
        </Link>
      ))}
    </div>
  );
}
