"use client";

import { useList, useTranslate, useUpdate } from "@refinedev/core";
import { Clock, Info, Paperclip, RotateCcw } from "lucide-react";
import { useState } from "react";

import { StatusBadge, TONE_CLASSES } from "@/components/ui/status-badge";
import { StepTypeIcon } from "@/components/ui/step-type-icon";
import { canSubmitTask, MAX_EVIDENCE_BYTES, takePickedFile, validateEvidence, type EvidenceError } from "@/lib/evidence";
import { formatDate, formatDateTime } from "@/lib/format";
import { slaProgress, TONE_SEVERITY, toneFromDaysLeft, toneFromSla, worstTone, type StatusTone } from "@/lib/status";
import { countText, daysLeftText, dueText } from "@/lib/time-text";
import type { MyTask, TaskState } from "@/types";

type Filter = "active" | "submitted" | "all";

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

/** A task's tone is the worse of its SLA tone and its asset's expiry tone. */
function taskTone(task: MyTask, now: Date): StatusTone {
  return worstTone(toneFromSla(slaProgress(task.assigned_at, task.due_at, now)), toneFromDaysLeft(task.days_left));
}

/** Priority: most severe tone first, then the nearest due date. */
function byPriority(now: Date) {
  return (a: MyTask, b: MyTask): number =>
    TONE_SEVERITY[taskTone(b, now)] - TONE_SEVERITY[taskTone(a, now)] ||
    new Date(a.due_at).getTime() - new Date(b.due_at).getTime();
}

export function TaskInbox() {
  const t = useTranslate();
  const [filter, setFilter] = useState<Filter>("active");
  const { result, query } = useList<MyTask>({
    // MOCK ONLY until GET /me/tasks exists; the API scopes tasks to the caller.
    resource: "tasks",
    pagination: { mode: "off" },
  });

  const all = result.data;
  const visible = all.filter((task) => FILTER_STATES[filter].includes(task.state));
  const activeCount = all.filter((task) => FILTER_STATES.active.includes(task.state)).length;

  return (
    <section>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="flex flex-wrap items-center gap-2 text-2xl font-bold">
            {t("tasks.title")}
            <span className="rounded-full bg-warning-soft px-2 py-0.5 text-[10px] font-medium text-warning-ink">
              {t("caseDetail.demoBadge")}
            </span>
          </h1>
          <p className="mt-1 text-sm text-muted">{t("tasks.subtitle")}</p>
        </div>
        {query.isSuccess && (
          <span className="text-sm font-medium text-muted">{countText("plural.openTasks", activeCount, t)}</span>
        )}
      </header>

      <div className="mb-4 rounded-lg bg-warning-soft border border-line p-3">
        <p className="text-sm text-warning-ink flex items-center gap-2">
          <Info className="size-4" aria-hidden />
          {t("tasks.demoNotice")}
        </p>
      </div>

      <div role="tablist" className="mb-4 inline-flex rounded-lg border border-line bg-surface p-1">
        {(Object.keys(FILTER_STATES) as Filter[]).map((key) => (
          <button
            key={key}
            role="tab"
            type="button"
            aria-selected={filter === key}
            onClick={() => setFilter(key)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium ${
              filter === key ? "bg-brand text-white" : "text-muted hover:text-ink"
            }`}
          >
            {t(FILTER_LABELS[key])}
          </button>
        ))}
      </div>

      {query.isLoading && <p className="text-muted">{t("app.loading")}</p>}
      {query.isError && <p className="text-danger-ink">{t("app.error")}</p>}
      {query.isSuccess && <TaskList tasks={visible} />}
    </section>
  );
}

function TaskList({ tasks }: { tasks: MyTask[] }) {
  const t = useTranslate();
  // Read once per mount so order and tones stay stable across re-renders. This component
  // only renders on the client after data loads, so "now" is the visit time.
  const [now] = useState(() => new Date());

  if (tasks.length === 0) {
    return <p className="rounded-xl border border-dashed border-line bg-surface p-8 text-center text-muted">{t("tasks.none")}</p>;
  }

  return (
    <ul className="space-y-3">
      {[...tasks].sort(byPriority(now)).map((task) => (
        <TaskCard key={task.id} task={task} now={now} />
      ))}
    </ul>
  );
}

function TaskCard({ task, now }: { task: MyTask; now: Date }) {
  const t = useTranslate();
  const { mutate, mutation } = useUpdate<MyTask>();
  const isPending = mutation.isPending;
  const [evidence, setEvidence] = useState<File | null>(null);
  const [evidenceError, setEvidenceError] = useState<EvidenceError | null>(null);
  const [failed, setFailed] = useState(false);
  const tone = taskTone(task, now);
  const actionable = task.state === "assigned" || task.state === "rejected" || task.state === "escalated";
  const canSubmit = canSubmitTask(task, evidence !== null);
  const missingEvidence = actionable && !canSubmit;

  const pickEvidence = (file: File | null): void => {
    const error = file ? validateEvidence(file) : null;
    setEvidenceError(error);
    setEvidence(error ? null : file);
  };

  const markDone = (): void => {
    if (!canSubmit) return;
    setFailed(false);
    // Mock only: the evidence file name stands in for the upload until the backend
    // publishes the task-completion endpoint (evidence_file_id).
    mutate(
      { resource: "tasks", id: task.id, values: { state: "submitted", evidence_name: evidence?.name ?? null } },
      { onError: () => setFailed(true) },
    );
  };

  return (
    <li className={`rounded-xl border border-line border-s-4 bg-surface p-4 shadow-sm ${TONE_CLASSES[tone].border}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
            <span className="font-mono" dir="ltr">{task.case_ref}</span>
            <span aria-hidden>•</span>
            <span>{task.branch_name} ({task.branch_code})</span>
            <span aria-hidden>•</span>
            <span>{t(`assetKinds.${task.asset_kind}`)}</span>
          </div>
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <StepTypeIcon type={task.step_type} className="size-4 text-muted" />
            {task.step_name}
          </h2>
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <StatusBadge tone={tone}>{t(`status.${tone}`)}</StatusBadge>
            <span className="rounded-full bg-canvas px-2.5 py-0.5 text-xs text-muted">
              {t(`taskStates.${task.state}`)}
            </span>
            {task.requires_evidence && (
              <span className="inline-flex items-center gap-1 text-xs text-muted">
                <Paperclip className="size-3.5" aria-hidden />
                {t("tasks.evidenceRequired")}
              </span>
            )}
            {task.attempts > 0 && (
              <span className="inline-flex items-center gap-1 text-xs text-escalated-ink">
                <RotateCcw className="size-3.5" aria-hidden />
                {t("tasks.attempts", { value: countText("plural.times", task.attempts, t) })}
              </span>
            )}
          </div>
        </div>

        <dl className="grid shrink-0 grid-cols-2 gap-x-6 gap-y-1 text-sm">
          <dt className="text-muted">{t("tasks.due")}</dt>
          <dd className="flex items-center gap-1 font-medium">
            <Clock className="size-3.5 text-muted" aria-hidden />
            <span title={formatDateTime(task.due_at)}>{dueText(task.due_at, now, t)}</span>
          </dd>
          <dt className="text-muted">{t("tasks.expiry")}</dt>
          <dd className="font-medium" title={formatDate(task.expiry_date)}>
            {daysLeftText(task.days_left, t)}
          </dd>
        </dl>
      </div>

      {task.return_reason && task.state === "rejected" && (
        <p className="mt-3 rounded-lg bg-escalated-soft px-3 py-2 text-sm text-escalated-ink">
          <span className="font-semibold">{t("tasks.returnReason")}: </span>
          {task.return_reason}
        </p>
      )}

      <div className="mt-3 flex flex-wrap items-center justify-end gap-3">
        {task.state === "submitted" && <span className="text-sm text-muted">{t("tasks.submittedNote")}</span>}
        {evidenceError && (
          <span role="alert" className="text-sm text-danger-ink">
            {evidenceError === "type"
              ? t("tasks.evidenceType")
              : t("tasks.evidenceSize", { mb: MAX_EVIDENCE_BYTES / (1024 * 1024) })}
          </span>
        )}
        {failed && (
          <span role="alert" className="text-sm text-danger-ink">
            {t("tasks.submitError")}
          </span>
        )}
        {actionable && task.requires_evidence && (
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-line px-3 py-1.5 text-sm text-muted hover:bg-canvas">
            <Paperclip className="size-4" aria-hidden />
            <span className="max-w-48 truncate">{evidence?.name ?? t("tasks.attachEvidence")}</span>
            <input
              type="file"
              accept="image/*,application/pdf"
              className="sr-only"
              onChange={(e) => pickEvidence(takePickedFile(e.target))}
            />
          </label>
        )}
        {actionable && (
          <button
            type="button"
            onClick={markDone}
            disabled={isPending || missingEvidence}
            title={missingEvidence ? t("tasks.evidenceFirst") : undefined}
            className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
          >
            {isPending ? t("tasks.submitting") : t("tasks.markDone")}
          </button>
        )}
      </div>
    </li>
  );
}
