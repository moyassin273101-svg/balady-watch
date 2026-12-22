"use client";

import { useTranslate } from "@refinedev/core";
import { useEffect, useRef, useState } from "react";

import { monthGrid, moveFocus, type YearMonth } from "@/lib/calendar";
import { formatMonth } from "@/lib/datetime";
import type { AssetItem } from "@/types";

import { DayCell } from "./day-cell";

const WEEKDAYS = ["sat", "sun", "mon", "tue", "wed", "thu", "fri"] as const;

/** The focused day: today when it is in the month, else the month's first day. */
function startDay(cells: (string | null)[][], today: string): string {
  const days = cells.flat().filter((d): d is string => d !== null);
  return days.includes(today) ? today : days[0];
}

export interface MonthGridProps {
  ym: YearMonth;
  today: string;
  days: Map<string, AssetItem[]>;
  onOpenDay: (day: string) => void;
}

/**
 * The month as an ARIA grid (RTL, Saturday first). One day is in the tab order; the arrows,
 * Home and End move between days (moveFocus), Enter opens the day's licenses. The parent
 * keys it by month, so a new month starts from its own first day (or today).
 */
export function MonthGrid({ ym, today, days, onOpenDay }: MonthGridProps) {
  const t = useTranslate();
  const weeks = monthGrid(ym);
  const [active, setActive] = useState(() => startDay(weeks, today));
  const cells = useRef(new Map<string, HTMLTableCellElement>());
  const moved = useRef(false);
  useEffect(() => {
    if (!moved.current) return;
    moved.current = false;
    cells.current.get(active)?.focus();
  }, [active]);

  const onKeyDown = (event: React.KeyboardEvent<HTMLTableElement>) => {
    const next = moveFocus(active, event.key, ym);
    if (!next) return;
    event.preventDefault();
    moved.current = true;
    setActive(next);
  };

  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-surface">
      <table role="grid" aria-label={t("calendar.gridLabel", { month: formatMonth(ym.year, ym.month) })} onKeyDown={onKeyDown} className="w-full table-fixed border-collapse">
        <thead className="bg-canvas">
          <tr>
            {WEEKDAYS.map((day) => (
              <th key={day} scope="col" className="px-2 py-2 text-center text-xs font-semibold text-muted">{t(`calendar.weekdays.${day}`)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {weeks.map((week, w) => (
            <tr key={w}>
              {week.map((day, d) =>
                day === null ? (
                  <td key={`pad-${w}-${d}`} className="h-28 border border-line bg-canvas/60" aria-hidden />
                ) : (
                  <DayCell
                    key={day}
                    day={day}
                    items={days.get(day) ?? []}
                    isToday={day === today}
                    active={day === active}
                    onFocusDay={setActive}
                    onOpenDay={onOpenDay}
                    cellRef={(el) => (el ? cells.current.set(day, el) : cells.current.delete(day))}
                  />
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
