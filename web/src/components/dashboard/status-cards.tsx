"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { bandHref, CARD_ORDER, percentOf } from "@/lib/license-dashboard";
import type { BandCounts } from "@/types";

import { BAND_STYLE, PANEL } from "./band-style";

/** Seven cards, one per band: the count, its share of all licenses, a link to the list with the same band and region (same total). */
export function StatusCards({ totals, total, region }: { totals: BandCounts; total: number; region: string | null }) {
  const t = useTranslate();
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-7">
      {CARD_ORDER.map((band) => (
        <Link
          key={band}
          href={bandHref(band, region)}
          className={`${PANEL} ${BAND_STYLE[band].card} p-4 transition-shadow hover:shadow-md focus-visible:outline-2 focus-visible:outline-brand`}
        >
          <p className="text-sm font-medium text-ink">{t(`licenseDashboard.bands.${band}`)}</p>
          <p className={`mt-2 text-3xl font-bold tabular-nums ${BAND_STYLE[band].number}`}>{totals[band]}</p>
          <p className="mt-1 text-xs text-muted tabular-nums">{t("licenseDashboard.ofTotal", { percent: percentOf(totals[band], total) })}</p>
        </Link>
      ))}
    </div>
  );
}
