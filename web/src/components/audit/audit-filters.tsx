"use client";

import { useTranslate } from "@refinedev/core";
import { Search, X } from "lucide-react";

import { actionLabel } from "./audit-labels";
import { BTN_SECONDARY } from "@/components/ui/form-bits";
import { isFiltered, NO_FILTERS, OUTCOMES, type AuditFilters, type AuditOutcome } from "@/lib/audit-log";
import { MAX_SEARCH_LENGTH } from "@/schemas/forms";

const CONTROL = "rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand";

interface AuditFilterBarProps {
  filters: AuditFilters;
  onChange: (filters: AuditFilters) => void;
  actors: string[];
  actions: string[];
}

/** Search, user, action, result and date range over the loaded entries. */
export function AuditFilterBar({ filters, onChange, actors, actions }: AuditFilterBarProps) {
  const t = useTranslate();
  const set = <K extends keyof AuditFilters>(key: K, value: AuditFilters[K]): void => onChange({ ...filters, [key]: value });
  return (
    <div className="mb-4 flex flex-wrap items-end gap-3">
      <label className="relative">
        <span className="sr-only">{t("audit.search")}</span>
        <Search className="pointer-events-none absolute top-1/2 start-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
        <input
          type="search"
          value={filters.q}
          maxLength={MAX_SEARCH_LENGTH}
          onChange={(e) => set("q", e.target.value)}
          placeholder={t("audit.search")}
          className="w-64 rounded-lg border border-line bg-surface py-2 pe-3 ps-9 text-sm outline-none focus:border-brand"
        />
      </label>
      <select aria-label={t("audit.actor")} value={filters.actor} onChange={(e) => set("actor", e.target.value)} className={CONTROL}>
        <option value="">{t("audit.allActors")}</option>
        {actors.map((actor) => <option key={actor} value={actor}>{actor}</option>)}
      </select>
      <select aria-label={t("audit.action")} value={filters.action} onChange={(e) => set("action", e.target.value)} className={CONTROL}>
        <option value="">{t("audit.allActions")}</option>
        {actions.map((action) => <option key={action} value={action}>{actionLabel(action, t)}</option>)}
      </select>
      <select
        aria-label={t("audit.outcome")}
        value={filters.outcome}
        onChange={(e) => set("outcome", e.target.value as AuditOutcome | "")}
        className={CONTROL}
      >
        <option value="">{t("audit.allOutcomes")}</option>
        {OUTCOMES.map((outcome) => <option key={outcome} value={outcome}>{t(`audit.outcomes.${outcome}`)}</option>)}
      </select>
      <label className="flex items-center gap-2 text-sm text-muted">
        {t("audit.from")}
        <input type="date" value={filters.from} max={filters.to || undefined} onChange={(e) => set("from", e.target.value)} className={CONTROL} />
      </label>
      <label className="flex items-center gap-2 text-sm text-muted">
        {t("audit.to")}
        <input type="date" value={filters.to} min={filters.from || undefined} onChange={(e) => set("to", e.target.value)} className={CONTROL} />
      </label>
      {isFiltered(filters) && (
        <button type="button" onClick={() => onChange(NO_FILTERS)} className={BTN_SECONDARY}>
          <X className="size-4" aria-hidden /> {t("audit.clear")}
        </button>
      )}
    </div>
  );
}
