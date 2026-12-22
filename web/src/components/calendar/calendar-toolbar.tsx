"use client";

import { useTranslate } from "@refinedev/core";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { AssetBranchSelect, AssetKindSelect } from "@/app/assets/filter-controls";
import { BTN_SECONDARY } from "@/components/ui/form-bits";
import { regionOptions, type CalendarFilters, type YearMonth } from "@/lib/calendar";
import { formatMonth } from "@/lib/datetime";
import type { BranchOut } from "@/types";

const SELECT = "rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand";

/** Previous / next month, «اليوم», and the month's name (announced when it changes). */
export function MonthNav({ ym, canPrev, canNext, onMonth, onToday }: {
  ym: YearMonth;
  canPrev: boolean;
  canNext: boolean;
  onMonth: (delta: number) => void;
  onToday: () => void;
}) {
  const t = useTranslate();
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button type="button" onClick={() => onMonth(-1)} disabled={!canPrev} className={BTN_SECONDARY} aria-label={t("calendar.prev")}>
        <ChevronRight className="size-4" aria-hidden />
      </button>
      <h2 aria-live="polite" className="min-w-36 text-center text-lg font-bold">{formatMonth(ym.year, ym.month)}</h2>
      <button type="button" onClick={() => onMonth(1)} disabled={!canNext} className={BTN_SECONDARY} aria-label={t("calendar.next")}>
        <ChevronLeft className="size-4" aria-hidden />
      </button>
      <button type="button" onClick={onToday} className={BTN_SECONDARY}>{t("calendar.today")}</button>
    </div>
  );
}

/** Region, branch and kind, as on /assets; every change goes to the address bar. */
export function CalendarFilterBar({
  filters,
  branches,
  onChange,
}: {
  filters: CalendarFilters;
  branches: BranchOut[];
  onChange: (next: CalendarFilters) => void;
}) {
  const t = useTranslate();
  const set = (field: keyof CalendarFilters) => (value: string) => onChange({ ...filters, [field]: value === "all" ? null : value });
  return (
    <div className="flex flex-wrap items-center gap-3">
      <label className="flex items-center gap-2 text-sm text-muted">
        <span className="sr-only">{t("calendar.region")}</span>
        <select value={filters.region ?? "all"} onChange={(e) => set("region")(e.target.value)} className={SELECT}>
          <option value="all">{t("calendar.allRegions")}</option>
          {regionOptions(branches).map((r) => (
            <option key={r.code} value={r.code}>{r.name ?? t("calendar.noRegion")}</option>
          ))}
        </select>
      </label>
      <AssetBranchSelect value={filters.branch ?? "all"} onChange={set("branch")} branches={branches} />
      <AssetKindSelect value={filters.kind ?? "all"} onChange={set("kind")} />
    </div>
  );
}
