"use client";

import { useTranslate } from "@refinedev/core";
import { Clock, Paperclip, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { StatusBadge, TONE_CLASSES } from "@/components/ui/status-badge";
import { StepTypeIcon } from "@/components/ui/step-type-icon";
import { canSubmitTask, MAX_EVIDENCE_BYTES, takePickedFile, validateEvidence, type EvidenceError } from "@/lib/evidence";
import { formatDate, formatDateTime } from "@/lib/format";
import { taskTone, type StatusTone } from "@/lib/status";
import { countText, daysLeftText, dueText } from "@/lib/time-text";
import type { MyTaskOut } from "@/types";

/** False until POST /tasks/{id}/complete exists (P2.5): "تم التنفيذ" stays disabled. */
const COMPLETE_API_READY = false;

function isActionable(task: MyTaskOut): boolean {
  return task.state === "assigned" || task.state === "rejected" || task.state === "escalated";
}

export function TaskCard({ task, now }: { task: MyTaskOut; now: Date }) {
  const t = useTranslate();
  const tone = taskTone(task);
  return (
    <li className={`rounded-xl border border-line border-s-4 bg-surface p-4 shadow-sm ${TONE_CLASSES[tone].border}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <TaskSummary task={task} tone={tone} />
        <TaskDates task={task} now={now} />
      </div>
      {task.return_reason && task.state === "rejected" && (
        <p className="mt-3 rounded-lg bg-escalated-soft px-3 py-2 text-sm text-escalated-ink">
          <span className="font-semibold">{t("tasks.returnReason")}: </span>
          {task.return_reason}
        </p>
      )}
      <TaskActions task={task} />
    </li>
  );
}

function TaskSummary({ task, tone }: { task: MyTaskOut; tone: StatusTone }) {
  const t = useTranslate();
  return (
    <div className="min-w-0 space-y-1">
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <Link href={`/cases/${task.case_id}`} className="font-mono hover:text-ink hover:underline" dir="ltr">
          {task.case_ref}
        </Link>
        <span aria-hidden>•</span>
        <span>{task.branch_name} ({task.branch_code})</span>
        <span aria-hidden>•</span>
        <span>{t(`assetKinds.${task.asset_kind}`, task.asset_kind)}</span>
      </div>
      <h2 className="flex items-center gap-2 text-base font-semibold">
        <StepTypeIcon type={task.step_type} className="size-4 text-muted" />
        {task.step_name}
      </h2>
      <div className="flex flex-wrap items-center gap-2 pt-1">
        <StatusBadge tone={tone}>{t(`status.${tone}`)}</StatusBadge>
        <span className="rounded-full bg-canvas px-2.5 py-0.5 text-xs text-muted">{t(`taskStates.${task.state}`)}</span>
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
  );
}

function TaskDates({ task, now }: { task: MyTaskOut; now: Date }) {
  const t = useTranslate();
  return (
    <dl className="grid shrink-0 grid-cols-2 gap-x-6 gap-y-1 text-sm">
      <dt className="text-muted">{t("tasks.due")}</dt>
      <dd className="flex items-center gap-1 font-medium">
        <Clock className="size-3.5 text-muted" aria-hidden />
        {task.due_at ? <span title={formatDateTime(task.due_at)}>{dueText(task.due_at, now, t)}</span> : "—"}
      </dd>
      <dt className="text-muted">{t("tasks.expiry")}</dt>
      <dd className="font-medium" title={formatDate(task.expiry_date)}>
        {daysLeftText(task.days_left, t)}
      </dd>
    </dl>
  );
}

function TaskActions({ task }: { task: MyTaskOut }) {
  const t = useTranslate();
  const [evidence, setEvidence] = useState<File | null>(null);
  const [evidenceError, setEvidenceError] = useState<EvidenceError | null>(null);
  const actionable = isActionable(task);
  const missingEvidence = actionable && !canSubmitTask(task, evidence !== null);
  const pickEvidence = (file: File | null): void => {
    const error = file ? validateEvidence(file) : null;
    setEvidenceError(error);
    setEvidence(error ? null : file);
  };

  return (
    <div className="mt-3 flex flex-wrap items-center justify-end gap-3">
      {(task.state === "submitted" || task.state === "checking") && (
        <span className="text-sm text-muted">{t("tasks.submittedNote")}</span>
      )}
      {evidenceError && (
        <span role="alert" className="text-sm text-danger-ink">
          {evidenceError === "type" ? t("tasks.evidenceType") : t("tasks.evidenceSize", { mb: MAX_EVIDENCE_BYTES / (1024 * 1024) })}
        </span>
      )}
      {actionable && task.requires_evidence && (
        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-line px-3 py-1.5 text-sm text-muted hover:bg-canvas">
          <Paperclip className="size-4" aria-hidden />
          <span className="max-w-48 truncate">{evidence?.name ?? t("tasks.attachEvidence")}</span>
          <input type="file" accept="image/*,application/pdf" className="sr-only" onChange={(e) => pickEvidence(takePickedFile(e.target))} />
        </label>
      )}
      {actionable && (
        <button
          type="button"
          disabled={!COMPLETE_API_READY || missingEvidence}
          title={!COMPLETE_API_READY ? t("tasks.markDoneDisabled") : missingEvidence ? t("tasks.evidenceFirst") : undefined}
          className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {t("tasks.markDone")}
        </button>
      )}
      {actionable && !COMPLETE_API_READY && <p className="w-full text-end text-xs text-warning-ink">{t("tasks.markDoneDisabled")}</p>}
    </div>
  );
}
