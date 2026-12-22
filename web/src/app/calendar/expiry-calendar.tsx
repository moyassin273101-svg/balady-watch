"use client";

import { useList, useTranslate } from "@refinedev/core";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { CalendarFilterBar, MonthNav } from "@/components/calendar/calendar-toolbar";
import { DayDialog } from "@/components/calendar/day-dialog";
import { MonthGrid } from "@/components/calendar/month-grid";
import { MonthSide } from "@/components/calendar/month-side";
import { Notice } from "@/components/ui/form-bits";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { useLoad } from "@/hooks/use-load";
import {
  FIRST_MONTH,
  calendarHref,
  compareMonths,
  groupByDay,
  lastMonth,
  monthOf,
  monthParam,
  monthSummary,
  readFilters,
  readMonth,
  shiftMonth,
  type CalendarFilters,
  type YearMonth,
} from "@/lib/calendar";
import { loadMonth } from "@/lib/calendar-api";
import { riyadhToday } from "@/lib/datetime";
import type { BranchOut } from "@/types";

/** The month and filters live in the address bar (`?month=YYYY-MM&region=&branch=&kind=`). */
function useCalendarQuery(today: string) {
  const params = useSearchParams();
  const router = useRouter();
  const ym = readMonth(params.get("month"), today);
  const filters = readFilters(params);
  const go = (month: YearMonth, next: CalendarFilters) => router.replace(calendarHref(month, next), { scroll: false });
  return { ym, filters, go };
}

/** Today in Riyadh, checked every minute so a page left open past midnight moves on. */
function useRiyadhToday(): string {
  const [today, setToday] = useState(() => riyadhToday(new Date()));
  useEffect(() => {
    const timer = window.setInterval(() => setToday(riyadhToday(new Date())), 60_000);
    return () => window.clearInterval(timer);
  }, []);
  return today;
}

export function ExpiryCalendar() {
  const t = useTranslate();
  const today = useRiyadhToday();
  const { ym, filters, go } = useCalendarQuery(today);
  const [openDay, setOpenDay] = useState<string | null>(null);
  const key = calendarHref(ym, filters);
  const month = useLoad(() => loadMonth(ym, today, filters), `${key}&today=${today}`);
  const branches = useList<BranchOut>({ resource: "branches", pagination: { mode: "off" } });
  const days = useMemo(() => groupByDay(month.data?.items ?? [], ym), [month.data, ym]);
  const summary = useMemo(() => monthSummary(days), [days]);
  const total = [...days.values()].reduce((sum, items) => sum + items.length, 0);

  return (
    <section>
      <header className="mb-6">
        <h1 className="text-2xl font-bold">{t("calendar.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("calendar.subtitle")}</p>
      </header>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <MonthNav
          ym={ym}
          canPrev={compareMonths(ym, FIRST_MONTH) > 0}
          canNext={compareMonths(ym, lastMonth(today)) < 0}
          onMonth={(delta) => go(shiftMonth(ym, delta), filters)}
          onToday={() => go(monthOf(today), filters)}
        />
        <CalendarFilterBar filters={filters} branches={branches.result.data} onChange={(next) => go(ym, next)} />
      </div>
      {month.loading && <LoadingState />}
      {month.error && <ErrorState error={month.error} onRetry={month.reload} />}
      {month.data && (
        <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
          <div className="space-y-3">
            {month.data.partial && <Notice tone="warning">{t("calendar.partial")}</Notice>}
            {total === 0 && <EmptyState message={t("calendar.empty")} hint={t("calendar.emptyHint")} />}
            <p className="text-xs text-muted">{t("calendar.keyboardHint")}</p>
            <MonthGrid key={monthParam(ym)} ym={ym} today={today} days={days} onOpenDay={setOpenDay} />
          </div>
          <MonthSide total={total} byKind={summary.byKind} renewing={summary.renewing} />
        </div>
      )}
      {openDay && <DayDialog day={openDay} items={days.get(openDay) ?? []} onClose={() => setOpenDay(null)} />}
    </section>
  );
}
