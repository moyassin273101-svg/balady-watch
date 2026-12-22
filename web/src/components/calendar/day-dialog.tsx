"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";
import { useEffect, useRef } from "react";

import { AssetStatusBadge } from "@/components/ui/asset-status-badge";
import { BTN_SECONDARY } from "@/components/ui/form-bits";
import { pillClass } from "@/components/ui/status-pill";
import { assetHref } from "@/lib/asset-status";
import { BAND_TONE, expiryBand } from "@/lib/calendar";
import { formatDayLong } from "@/lib/datetime";
import { daysLeftText } from "@/lib/time-text";
import type { AssetItem } from "@/types";

/** Every license of one day (from «+N», or Enter on the day): each opens its license page. */
export function DayDialog({ day, items, onClose }: { day: string; items: AssetItem[]; onClose: () => void }) {
  const t = useTranslate();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  // Closing the native dialog first gives the focus back to the day that opened it.
  const close = () => {
    ref.current?.close();
    onClose();
  };
  return (
    <dialog
      ref={ref}
      onCancel={(event) => (event.preventDefault(), close())}
      aria-labelledby="calendar-day-title"
      className="m-auto w-full max-w-lg rounded-xl border border-line bg-surface p-5 text-ink backdrop:bg-ink/40"
    >
      <h2 id="calendar-day-title" className="text-lg font-bold">{t("calendar.dayTitle", { day: formatDayLong(day) })}</h2>
      <ul className="mt-4 max-h-[60vh] divide-y divide-line overflow-y-auto">
        {items.map((item) => {
          const band = expiryBand(item.days_left);
          return (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <Link href={assetHref(item)} className="min-w-0 text-sm">
                <span className="font-semibold text-brand underline">{t(`assetKinds.${item.kind}`, item.kind)}</span>
                <span className="ms-2 text-muted">{item.branch_name} (<span dir="ltr">{item.branch_code}</span>)</span>
              </Link>
              <span className="flex items-center gap-2">
                <span className={pillClass(BAND_TONE[band])}>{t(`calendar.bands.${band}`)} · {daysLeftText(item.days_left, t)}</span>
                <AssetStatusBadge status={item.status} />
              </span>
            </li>
          );
        })}
      </ul>
      <div className="mt-5 flex justify-end">
        <button type="button" onClick={close} className={BTN_SECONDARY}>{t("calendar.close")}</button>
      </div>
    </dialog>
  );
}
