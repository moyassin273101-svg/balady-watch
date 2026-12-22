import { Search, X } from "lucide-react";
import { useTranslate } from "@refinedev/core";

import { KINDS, EXPIRY_OPTIONS } from "./filters";
import { FILTER_STATUSES, assetStatusKey } from "@/lib/asset-status";
import { assetSearch, MAX_SEARCH_LENGTH } from "@/schemas/forms";
import { NO_REGION, type LicenseBand } from "@/lib/license-dashboard";
import type { BranchOut } from "@/types";

type AssetFilterState = {
  branch: string;
  kind: string;
  expiry: string;
  status: string;
  searchInput: string;
};

type AssetFilterActions = {
  setBranch: (v: string) => void;
  setKind: (v: string) => void;
  setExpiry: (v: string) => void;
  setStatus: (v: string) => void;
  setSearchInput: (v: string) => void;
  setPage: (p: number) => void;
};

export function AssetFilters({
  filters,
  actions,
  branches,
}: {
  filters: AssetFilterState;
  actions: AssetFilterActions;
  branches: BranchOut[];
}) {
  // Every select narrows the result set, so it starts again from page 1 (search resets
  // the page itself after its debounce).
  const resetPage = (set: (v: string) => void) => (v: string) => {
    set(v);
    actions.setPage(1);
  };
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3">
      <AssetSearch value={filters.searchInput} onChange={actions.setSearchInput} />
      <AssetBranchSelect value={filters.branch} onChange={resetPage(actions.setBranch)} branches={branches} />
      <AssetKindSelect value={filters.kind} onChange={resetPage(actions.setKind)} />
      <AssetExpirySelect value={filters.expiry} onChange={resetPage(actions.setExpiry)} />
      <AssetStatusSelect value={filters.status} onChange={resetPage(actions.setStatus)} />
    </div>
  );
}

function AssetSearch({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useTranslate();
  const tooLong = !assetSearch.safeParse(value.trim()).success;
  return (
    <label className="relative">
      <span className="sr-only">{t("assets.searchPlaceholder")}</span>
      <Search className="pointer-events-none absolute top-1/2 start-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={t("assets.searchPlaceholder")}
        aria-invalid={tooLong}
        className="w-56 rounded-lg border border-line bg-surface py-2 pe-3 ps-9 text-sm outline-none focus:border-brand"
      />
      {tooLong && (
        <span role="alert" className="absolute start-0 top-full mt-1 w-72 text-xs text-danger-ink">
          {t("validation.searchTooLong", { max: MAX_SEARCH_LENGTH })}
        </span>
      )}
    </label>
  );
}

export function AssetBranchSelect({
  value,
  onChange,
  branches,
}: {
  value: string;
  onChange: (v: string) => void;
  branches: BranchOut[];
}) {
  const t = useTranslate();
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      <span className="sr-only">{t("assets.branch")}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        <option value="all">{t("assets.allBranches")}</option>
        {branches.map((b) => (
          <option key={b.code} value={b.code}>
            {b.name} ({b.code})
          </option>
        ))}
      </select>
    </label>
  );
}

export function AssetKindSelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useTranslate();
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      <span className="sr-only">{t("assets.kind")}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        <option value="all">{t("assets.allKinds")}</option>
        {KINDS.map((value) => (
          <option key={value} value={value}>{t(`assetKinds.${value}`, value)}</option>
        ))}
      </select>
    </label>
  );
}

function AssetExpirySelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useTranslate();
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      <span className="sr-only">{t("assets.expiryFilter")}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        {EXPIRY_OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {t(option.key, "days" in option ? { days: option.days } : undefined)}
          </option>
        ))}
      </select>
    </label>
  );
}

function AssetStatusSelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useTranslate();
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      <span className="sr-only">{t("assets.status")}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        <option value="all">{t("assets.allStatuses")}</option>
        {FILTER_STATUSES.map((status) => (
          <option key={status} value={status}>{t(assetStatusKey(status), status)}</option>
        ))}
      </select>
    </label>
  );
}

/** The filter the dashboard opened this list with (the card's exact band), and a button that drops it. */
export function DashboardFilterChip({ band, region, clear }: { band: LicenseBand | null; region: string | null; clear: () => void }) {
  const t = useTranslate();
  if (!band && !region) return null;
  const parts = [band ? t(`licenseDashboard.bands.${band}`) : null, region ? `${t("assets.region")}: ${region === NO_REGION ? t("licenseDashboard.noRegion") : region}` : null].filter(Boolean);
  return (
    <p className="mb-4 flex flex-wrap items-center gap-2 text-sm">
      <span className="text-muted">{t("assets.fromDashboard")}</span>
      <button type="button" onClick={clear} className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-medium text-brand">
        {parts.join(" • ")}
        <X className="size-3" aria-label={t("assets.clearDashboardFilter")} />
      </button>
    </p>
  );
}
