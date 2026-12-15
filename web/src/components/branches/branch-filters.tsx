"use client";

import { useTranslate } from "@refinedev/core";
import { Search, X } from "lucide-react";

import { BTN_SECONDARY } from "@/components/ui/form-bits";
import { BRANCH_STATUSES, NO_BRANCH_FILTERS, type BranchFilters, type BranchStatus } from "@/lib/branch-profile";
import { MAX_SEARCH_LENGTH } from "@/schemas/forms";

const CONTROL = "rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand";

interface BranchFilterBarProps {
  filters: BranchFilters;
  onChange: (filters: BranchFilters) => void;
  cities: string[];
  regions: { code: string; name: string }[];
}

export function BranchFilterBar({ filters, onChange, cities, regions }: BranchFilterBarProps) {
  const t = useTranslate();
  const set = <K extends keyof BranchFilters>(key: K, value: BranchFilters[K]): void => onChange({ ...filters, [key]: value });
  const active = filters.q !== "" || filters.region !== "" || filters.city !== "" || filters.status !== "";
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3">
      <label className="relative">
        <span className="sr-only">{t("branches.search")}</span>
        <Search className="pointer-events-none absolute top-1/2 start-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
        <input
          type="search"
          value={filters.q}
          maxLength={MAX_SEARCH_LENGTH}
          onChange={(e) => set("q", e.target.value)}
          placeholder={t("branches.search")}
          className="w-64 rounded-lg border border-line bg-surface py-2 pe-3 ps-9 text-sm outline-none focus:border-brand"
        />
      </label>
      <select aria-label={t("branches.region")} value={filters.region} onChange={(e) => set("region", e.target.value)} className={CONTROL}>
        <option value="">{t("branches.allRegions")}</option>
        {regions.map((region) => <option key={region.code} value={region.code}>{region.name}</option>)}
      </select>
      <select aria-label={t("branches.city")} value={filters.city} onChange={(e) => set("city", e.target.value)} className={CONTROL}>
        <option value="">{t("branches.allCities")}</option>
        {cities.map((city) => <option key={city} value={city}>{city}</option>)}
      </select>
      <select
        aria-label={t("branches.status")}
        value={filters.status}
        onChange={(e) => set("status", e.target.value as BranchStatus | "")}
        className={CONTROL}
      >
        <option value="">{t("branches.allStatuses")}</option>
        {BRANCH_STATUSES.map((status) => <option key={status} value={status}>{t(`branches.statuses.${status}`)}</option>)}
      </select>
      {active && (
        <button type="button" onClick={() => onChange(NO_BRANCH_FILTERS)} className={BTN_SECONDARY}>
          <X className="size-4" aria-hidden /> {t("branches.clear")}
        </button>
      )}
    </div>
  );
}
