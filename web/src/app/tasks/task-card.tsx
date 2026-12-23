"use client";

import { useInvalidate, useTranslate } from "@refinedev/core";
import { Clock, Paperclip, RotateCcw } from "lucide-react";
import Link from "next/link";

import { StatusBadge, TONE_CLASSES } from "@/components/ui/status-badge";
import { pillClass } from "@/components/ui/status-pill";
import { StepTypeIcon } from "@/components/ui/step-type-icon";
import { ClosureDecisionAction } from "@/components/tasks/closure-decision-action";
import { MasarBranchAction } from "@/components/tasks/masar-branch-action";
import { TaskActionForm } from "@/components/tasks/task-action-form";
import { WaitingNote } from "@/components/tasks/waiting-note";
import { formatDate, formatDateTime } from "@/lib/datetime";
import { slaStageBadge, taskTone, type StatusTone } from "@/lib/status";
import { countText, daysLeftText, dueText } from "@/lib/time-text";
import type { MyTaskOut } from "@/types";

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
      {/* /me/tasks has no case state: the waiting stage cannot be told here ("needs backend"). */}
      {task.waiting_ar && <WaitingNote text={task.waiting_ar} tone="normal" />}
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
        <SlaStageBadge stage={task.sla_stage} />
        <span className={pillClass("neutral")}>{t(`taskStates.${task.state}`, task.state)}</span>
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
  const invalidate = useInvalidate();
  // The inbox is a useInfiniteList (key action "infinite"), which "list" does not reach.
  const refresh = (): void => void invalidate({ resource: "tasks", invalidates: ["resourceAll"] });
  if (task.state === "submitted" || task.state === "checking") {
    return <p className="mt-3 text-end text-sm text-muted">{t("tasks.submittedNote")}</p>;
  }
  return (
    <>
      <MasarBranchAction task={task} onDone={refresh} />
      <ClosureDecisionAction task={task} branchCode={task.branch_code} onDone={refresh} />
      <TaskActionForm task={task} caseId={task.case_id} onDone={refresh} />
    </>
  );
}

/** DESIGN §5: 50% reminder (yellow), 100% overdue (orange), 150% escalated (red). */
function SlaStageBadge({ stage }: { stage: number | null }) {
  const t = useTranslate();
  const badge = slaStageBadge(stage);
  if (!badge) return null;
  return <StatusBadge tone={badge.tone}>{t(badge.key)}</StatusBadge>;
}
