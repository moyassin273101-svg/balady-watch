"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { PILL_TONE } from "@/components/ui/status-pill";
import { assetHref } from "@/lib/asset-status";
import { BAND_TONE, expiryBand } from "@/lib/calendar";
import { daysLeftText } from "@/lib/time-text";
import type { AssetItem } from "@/types";

/** The chip's whole meaning in words, for screen readers and the hover title. */
export function useChipLabel(): (item: AssetItem) => string {
  const t = useTranslate();
  return (item) =>
    t("calendar.chipLabel", {
      kind: t(`assetKinds.${item.kind}`, item.kind),
      branch: item.branch_code,
      band: t(`calendar.bands.${expiryBand(item.days_left)}`),
      daysLeft: daysLeftText(item.days_left, t),
    });
}

/**
 * One license in a day cell: kind and branch code, in the band's status-pill colour, with the
 * band in text too (the colour is never alone). Opens the license page. Out of the tab order:
 * the keyboard reaches the day's licenses through the day list (Enter on the day).
 */
export function ExpiryChip({ item }: { item: AssetItem }) {
  const t = useTranslate();
  const label = useChipLabel()(item);
  const band = expiryBand(item.days_left);
  return (
    <Link
      href={assetHref(item)}
      tabIndex={-1}
      aria-label={label}
      title={label}
      className={`block w-full rounded-md px-1.5 py-0.5 text-[11px] font-semibold leading-4 ${PILL_TONE[BAND_TONE[band]]}`}
    >
      <span className="block truncate">{t(`assetKinds.${item.kind}`, item.kind)}</span>
      <span className="flex items-center justify-between gap-1">
        <span dir="ltr" className="truncate font-mono">{item.branch_code}</span>
        <span className="shrink-0">{t(`calendar.bands.${band}`)}</span>
      </span>
    </Link>
  );
}
