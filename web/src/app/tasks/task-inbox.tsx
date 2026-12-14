"use client";

import { useTranslate } from "@refinedev/core";
import { useState } from "react";

import { LoadMore } from "@/components/ui/load-more";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { usePagedList } from "@/hooks/use-paged-list";
import { countText } from "@/lib/time-text";
import type { MyTaskOut, TaskState } from "@/types";

import { TaskCard } from "./task-card";

type Filter = "active" | "submitted" | "all";

const EMPTY_MESSAGES: Record<Filter, string> = {
  active: "tasks.noneActive",
  submitted: "tasks.noneSubmitted",
  all: "tasks.none",
};

/** GET /me/tasks returns open tasks; "submitted"/"checking" wait for verification. */
const FILTER_STATES: Record<Filter, TaskState[] | null> = {
  active: ["assigned", "rejected", "escalated"],
  submitted: ["submitted", "checking"],
  // No state filter: a task in a state the web does not know yet stays in the list.
  all: null,
};
const inFilter = (filter: Filter, state: TaskState): boolean => FILTER_STATES[filter]?.includes(state) ?? true;

const FILTER_LABELS: Record<Filter, string> = {
  active: "tasks.filterActive",
  submitted: "tasks.filterSubmitted",
  all: "tasks.filterAll",
};

export function TaskInbox() {
  const t = useTranslate();
  const [filter, setFilter] = useState<Filter>("active");
  // The API scopes tasks to the caller and orders them: overdue first, then nearest due date.
  // Loaded in pages («تحميل المزيد»); the tabs filter the rows loaded so far.
  const { query, rows: all, total, hasMore, loadingMore, loadMore } = usePagedList<MyTaskOut>("tasks");
  const visible = all.filter((task) => inFilter(filter, task.state));
  const activeCount = all.filter((task) => inFilter("active", task.state)).length;

  return (
    <section>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">{t("tasks.title")}</h1>
          <p className="mt-1 text-sm text-muted">{t("tasks.subtitle")}</p>
        </div>
        {query.isSuccess && (
          <span className="text-sm font-medium text-muted">
            {countText("plural.openTasks", activeCount, t)}
            {total > all.length && ` • ${t("tasks.showingOf", { shown: all.length, count: total })}`}
          </span>
        )}
      </header>
      <FilterTabs value={filter} onChange={setFilter} />
      {query.isLoading && <LoadingState />}
      {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
      {query.isSuccess && <TaskList tasks={visible} filter={filter} />}
      {query.isSuccess && (
        <LoadMore shown={all.length} total={total} hasMore={hasMore} busy={loadingMore} onLoadMore={loadMore} />
      )}
    </section>
  );
}

function FilterTabs({ value, onChange }: { value: Filter; onChange: (filter: Filter) => void }) {
  const t = useTranslate();
  return (
    <div role="tablist" className="mb-4 inline-flex rounded-lg border border-line bg-surface p-1">
      {(Object.keys(FILTER_STATES) as Filter[]).map((key) => (
        <button
          key={key}
          role="tab"
          type="button"
          aria-selected={value === key}
          onClick={() => onChange(key)}
          className={`rounded-md px-3 py-1.5 text-sm font-medium ${
            value === key ? "bg-brand text-white" : "text-muted hover:text-ink"
          }`}
        >
          {t(FILTER_LABELS[key])}
        </button>
      ))}
    </div>
  );
}

function TaskList({ tasks, filter }: { tasks: MyTaskOut[]; filter: Filter }) {
  const t = useTranslate();
  // Read once per mount so the due texts stay stable across re-renders. This component
  // only renders on the client after data loads, so "now" is the visit time.
  const [now] = useState(() => new Date());

  if (tasks.length === 0) {
    return <EmptyState message={t(EMPTY_MESSAGES[filter])} hint={filter === "active" ? t("tasks.noneActiveHint") : undefined} />;
  }
  return (
    <ul className="space-y-3">
      {tasks.map((task) => (
        <TaskCard key={task.id} task={task} now={now} />
      ))}
    </ul>
  );
}
