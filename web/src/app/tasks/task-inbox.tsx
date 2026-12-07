"use client";

import { useList, useTranslate } from "@refinedev/core";
import { useState } from "react";

import { countText } from "@/lib/time-text";
import type { MyTaskOut, TaskState } from "@/types";

import { TaskCard } from "./task-card";

type Filter = "active" | "submitted" | "all";

/** GET /me/tasks returns open tasks; "submitted"/"checking" wait for verification. */
const FILTER_STATES: Record<Filter, TaskState[]> = {
  active: ["assigned", "rejected", "escalated"],
  submitted: ["submitted", "checking"],
  all: ["pending", "assigned", "submitted", "checking", "done", "rejected", "escalated", "cancelled", "skipped"],
};

const FILTER_LABELS: Record<Filter, string> = {
  active: "tasks.filterActive",
  submitted: "tasks.filterSubmitted",
  all: "tasks.filterAll",
};

export function TaskInbox() {
  const t = useTranslate();
  const [filter, setFilter] = useState<Filter>("active");
  // The API scopes tasks to the caller and orders them: overdue first, then nearest due date.
  const { result, query } = useList<MyTaskOut>({ resource: "tasks", pagination: { mode: "off" } });
  const all = result.data;
  const visible = all.filter((task) => FILTER_STATES[filter].includes(task.state));
  const activeCount = all.filter((task) => FILTER_STATES.active.includes(task.state)).length;
  const total = result.total ?? all.length;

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
      {query.isLoading && <p className="text-muted">{t("app.loading")}</p>}
      {query.isError && (
        <p role="alert" className="text-danger-ink">
          {query.error?.message ?? t("app.error")}
        </p>
      )}
      {query.isSuccess && <TaskList tasks={visible} />}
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

function TaskList({ tasks }: { tasks: MyTaskOut[] }) {
  const t = useTranslate();
  // Read once per mount so the due texts stay stable across re-renders. This component
  // only renders on the client after data loads, so "now" is the visit time.
  const [now] = useState(() => new Date());

  if (tasks.length === 0) {
    return <p className="rounded-xl border border-dashed border-line bg-surface p-8 text-center text-muted">{t("tasks.none")}</p>;
  }
  return (
    <ul className="space-y-3">
      {tasks.map((task) => (
        <TaskCard key={task.id} task={task} now={now} />
      ))}
    </ul>
  );
}
