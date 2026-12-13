"use client";

import { useTranslate } from "@refinedev/core";

import { CASE_KINDS, CASE_STATES, type CaseFilterState } from "@/lib/case-filters";
import type { BranchOut } from "@/types";

const SELECT = "rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand";

interface CaseFiltersProps {
  value: CaseFilterState;
  onChange: (next: CaseFilterState) => void;
  branches: BranchOut[];
}

/** Stage, branch and kind: the filters GET /cases applies on the server. */
export function CaseFilters({ value, onChange, branches }: CaseFiltersProps) {
  const t = useTranslate();
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3">
      <FilterSelect label={t("cases.state")} value={value.state} onChange={(state) => onChange({ ...value, state })}>
        <option value="all">{t("cases.allStates")}</option>
        {CASE_STATES.map((state) => (
          <option key={state} value={state}>{t(`caseStates.${state}`)}</option>
        ))}
      </FilterSelect>
      <FilterSelect label={t("cases.branch")} value={value.branch} onChange={(branch) => onChange({ ...value, branch })}>
        <option value="all">{t("assets.allBranches")}</option>
        {branches.map((b) => (
          <option key={b.code} value={b.code}>{b.name} ({b.code})</option>
        ))}
      </FilterSelect>
      <FilterSelect label={t("cases.asset")} value={value.kind} onChange={(kind) => onChange({ ...value, kind })}>
        <option value="all">{t("assets.allKinds")}</option>
        {CASE_KINDS.map((kind) => (
          <option key={kind} value={kind}>{t(`assetKinds.${kind}`, kind)}</option>
        ))}
      </FilterSelect>
    </div>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  children,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  children: React.ReactNode;
}) {
  return (
    <label>
      <span className="sr-only">{label}</span>
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} className={SELECT}>
        {children}
      </select>
    </label>
  );
}
