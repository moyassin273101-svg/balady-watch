"use client";

import { useTranslate } from "@refinedev/core";

import { overflow } from "@/lib/calendar";
import { formatDayLong } from "@/lib/datetime";
import { countText } from "@/lib/time-text";
import type { AssetItem } from "@/types";

import { ExpiryChip } from "./expiry-chip";

export interface DayCellProps {
  day: string;
  items: AssetItem[];
  isToday: boolean;
  /** The one cell in the tab order (roving tabindex). */
  active: boolean;
  onFocusDay: (day: string) => void;
  onOpenDay: (day: string) => void;
  cellRef: (el: HTMLTableCellElement | null) => void;
}

/** A day of the month: its number, up to three chips and «+N» for the rest. */
export function DayCell({ day, items, isToday, active, onFocusDay, onOpenDay, cellRef }: DayCellProps) {
  const t = useTranslate();
  const { shown, more } = overflow(items);
  const dayText = formatDayLong(day);
  const label = `${t("calendar.dayLabel", { day: dayText, count: countText("plural.licenses", items.length, t) })}${isToday ? `، ${t("calendar.todayMark")}` : ""}`;
  return (
    <td
      ref={cellRef}
      role="gridcell"
      tabIndex={active ? 0 : -1}
      aria-label={label}
      aria-current={isToday ? "date" : undefined}
      onFocus={() => onFocusDay(day)}
      onKeyDown={(event) => {
        // A chip that took the focus (a mouse click) keeps its own Enter: it opens the license.
        if (event.target !== event.currentTarget) return;
        if ((event.key === "Enter" || event.key === " ") && items.length > 0) {
          event.preventDefault();
          onOpenDay(day);
        }
      }}
      className={`h-28 min-w-28 border border-line p-1.5 align-top outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-inset ${isToday ? "bg-brand-soft/40" : "bg-surface"}`}
    >
      <span className={`mb-1 inline-flex size-6 items-center justify-center rounded-full text-xs font-bold ${isToday ? "bg-brand text-white" : "text-ink"}`}>
        {Number(day.slice(8, 10))}
      </span>
      <div className="space-y-1">
        {shown.map((item) => <ExpiryChip key={item.id} item={item} />)}
        {more > 0 && (
          <button
            type="button"
            tabIndex={-1}
            onClick={() => onOpenDay(day)}
            aria-label={t("calendar.moreLabel", { day: dayText, count: items.length })}
            className="w-full rounded-md border border-line bg-canvas px-1.5 py-0.5 text-start text-[11px] font-semibold text-brand hover:bg-brand-soft"
          >
            <bdi dir="ltr">{t("calendar.more", { count: more })}</bdi>
          </button>
        )}
      </div>
    </td>
  );
}
