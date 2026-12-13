"use client";

import { useList, useTranslate } from "@refinedev/core";
import { SquareKanban, Table2 } from "lucide-react";
import { useMemo, useState } from "react";

import { LoadMore } from "@/components/ui/load-more";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { usePagedList } from "@/hooks/use-paged-list";
import { NO_CASE_FILTER, buildCaseFilters, type CaseFilterState } from "@/lib/case-filters";
import type { BranchOut, CaseItem } from "@/types";

import { CaseFilters } from "./case-filters";
import { CaseTable, Kanban } from "./case-views";

type View = "kanban" | "table";

export function CaseBoard() {
  const t = useTranslate();
  const [view, setView] = useState<View>("kanban");
  const [filter, setFilter] = useState<CaseFilterState>(NO_CASE_FILTER);
  const filters = useMemo(() => buildCaseFilters(filter), [filter]);
  const { query, rows, total, hasMore, loadingMore, loadMore } = usePagedList<CaseItem>("cases", filters);
  const branches = useList<BranchOut>({ resource: "branches", pagination: { mode: "off" } });
  const filtered = filters.length > 0;

  return (
    <section>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">{t("cases.title")}</h1>
          <p className="mt-1 text-sm text-muted">{t("cases.subtitle")}</p>
        </div>
        <div className="flex items-center gap-4">
          {query.isSuccess && (
            <span className="text-sm font-medium text-muted">
              {total > rows.length
                ? t("cases.showingOf", { shown: rows.length, count: total })
                : t("cases.total", { count: total })}
            </span>
          )}
          <ViewTabs view={view} onChange={setView} />
        </div>
      </header>
      <CaseFilters value={filter} onChange={setFilter} branches={branches.result.data} />

      {query.isLoading && <LoadingState />}
      {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
      {query.isSuccess && rows.length === 0 && (
        <EmptyState
          message={t(filtered ? "cases.noneFiltered" : "cases.none")}
          hint={t(filtered ? "cases.noneFilteredHint" : "cases.noneHint")}
        />
      )}
      {query.isSuccess && rows.length > 0 && (
        <>
          {view === "kanban" ? <Kanban cases={rows} /> : <CaseTable cases={rows} />}
          <LoadMore shown={rows.length} total={total} hasMore={hasMore} busy={loadingMore} onLoadMore={loadMore} />
        </>
      )}
    </section>
  );
}

function ViewTabs({ view, onChange }: { view: View; onChange: (view: View) => void }) {
  const t = useTranslate();
  return (
    <div role="tablist" className="inline-flex rounded-lg border border-line bg-surface p-1">
      {(
        [
          ["kanban", "cases.viewKanban", SquareKanban],
          ["table", "cases.viewTable", Table2],
        ] as const
      ).map(([key, label, Icon]) => (
        <button
          key={key}
          role="tab"
          type="button"
          aria-selected={view === key}
          onClick={() => onChange(key)}
          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium ${
            view === key ? "bg-brand text-white" : "text-muted hover:text-ink"
          }`}
        >
          <Icon className="size-4" aria-hidden />
          {t(label)}
        </button>
      ))}
    </div>
  );
}
