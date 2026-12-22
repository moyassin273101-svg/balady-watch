"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { PANEL } from "@/components/dashboard/band-style";
import { pillClass } from "@/components/ui/status-pill";
import { assetHref } from "@/lib/asset-status";
import { BAND_TONE, type ExpiryBand } from "@/lib/calendar";
import { formatDate } from "@/lib/datetime";
import type { AssetItem } from "@/types";

const BANDS: ExpiryBand[] = ["expired", "within30", "within90", "ok"];

/** «هذا الشهر»: the month's total, the count by kind and the licenses already in renewal. */
export function MonthSide({ total, byKind, renewing }: { total: number; byKind: [string, number][]; renewing: AssetItem[] }) {
  const t = useTranslate();
  return (
    <aside className="space-y-4">
      <section className={`${PANEL} p-5`} aria-labelledby="calendar-month-title">
        <h2 id="calendar-month-title" className="text-base font-bold">{t("calendar.thisMonth")}</h2>
        <p className="mt-1 text-sm text-muted">{t("calendar.monthTotal", { count: total })}</p>
        {byKind.length > 0 && (
          <>
            <h3 className="mb-2 mt-4 text-sm font-semibold">{t("calendar.byKind")}</h3>
            <ul className="space-y-1.5 text-sm">
              {byKind.map(([kind, count]) => (
                <li key={kind} className="flex items-center justify-between gap-2">
                  <span>{t(`assetKinds.${kind}`, kind)}</span>
                  <span className="font-semibold">{count}</span>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
      <section className={`${PANEL} p-5`} aria-labelledby="calendar-renewing-title">
        <h2 id="calendar-renewing-title" className="mb-2 text-base font-bold">{t("calendar.renewing")}</h2>
        {renewing.length === 0 ? (
          <p className="text-sm text-muted">{t("calendar.noneRenewing")}</p>
        ) : (
          <ul className="space-y-2 text-sm">
            {renewing.map((item) => (
              <li key={item.id}>
                <Link href={assetHref(item)} className="text-brand underline">{t(`assetKinds.${item.kind}`, item.kind)}</Link>
                <span className="ms-1 text-muted">· <span dir="ltr">{item.branch_code}</span> · {formatDate(item.expiry_date)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className={`${PANEL} p-5`} aria-labelledby="calendar-legend-title">
        <h2 id="calendar-legend-title" className="mb-2 text-base font-bold">{t("calendar.legend")}</h2>
        <ul className="flex flex-wrap gap-2">
          {BANDS.map((band) => <li key={band} className={pillClass(BAND_TONE[band])}>{t(`calendar.bands.${band}`)}</li>)}
        </ul>
      </section>
    </aside>
  );
}
