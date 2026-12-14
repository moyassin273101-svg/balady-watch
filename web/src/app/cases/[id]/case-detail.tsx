"use client";

import { useTranslate } from "@refinedev/core";
import { Check, Circle, CircleDashed, ListChecks, Loader2, SkipForward, type LucideIcon } from "lucide-react";

import { AgentPanel } from "@/components/agent/agent-panel";
import { CaseRobotPanel } from "@/components/robot/case-robot-panel";
import { CaseTaskPanel } from "@/components/tasks/case-task-panel";
import { StatusBadge } from "@/components/ui/status-badge";
import { StepTypeIcon } from "@/components/ui/step-type-icon";
import { useCaseLive } from "@/hooks/use-case-live";
import { CaseTypeBadge } from "@/components/cases/case-type-badge";
import { CaseAssetStatus } from "@/components/cases/case-asset-status";
import { formatDateTime } from "@/lib/datetime";
import { toneFromDaysLeft } from "@/lib/status";
import { daysLeftText } from "@/lib/time-text";
import type { CaseDetail as CaseDetailData, TaskOut, TimelineStepView, TimelineUiState } from "@/types";

/** Map a contract task state to the timeline presentation state. */
function timelineState(state: TaskOut["state"]): TimelineUiState {
  switch (state) {
    case "done":
      return "done";
    case "skipped":
    case "cancelled":
      return "skipped";
    case "upcoming":
      return "upcoming";
    case "pending":
      return "not_started";
    case "assigned":
    case "submitted":
    case "checking":
    case "rejected":
    case "escalated":
      return "active";
    default:
      // A state the web does not know yet: a neutral row labelled with the API's own value.
      return "unknown";
  }
}

function buildSteps(c: CaseDetailData): TimelineStepView[] {
  return c.timeline.map((task) => {
    const isCurrent =
      c.current_step?.name === task.step_name &&
      task.state !== "done" &&
      task.state !== "skipped" &&
      task.state !== "upcoming";
    return {
      seq: task.seq,
      name: task.step_name,
      type: task.step_type,
      state: isCurrent ? "active" : timelineState(task.state),
      rawState: task.state,
      assignee: task.assignee?.name ?? null,
      at: task.completed_at,
    };
  });
}

/** `onChanged` refetches the case when the live stream reports a task or case change. */
export function CaseDetail({ c, onChanged }: { c: CaseDetailData; onChanged: () => void }) {
  const t = useTranslate();
  const steps = buildSteps(c);
  const live = useCaseLive(c, onChanged);

  return (
    <div className="mt-2">
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold">{t(`assetKinds.${c.asset_kind}`, c.asset_kind)}</h1>
            <CaseTypeBadge trigger={c.trigger} />
            <span className="rounded-full bg-canvas px-2.5 py-0.5 text-xs font-medium text-muted">
              {t(`caseStates.${c.state}`, c.state)}
            </span>
          </div>
          <p className="mt-1 text-sm text-muted">
            <span className="font-mono" dir="ltr">
              {c.ref}
            </span>{" "}
            • {c.branch_name} ({c.branch_code})
          </p>
          <CaseAssetStatus c={c} />
        </div>
        <StatusBadge tone={toneFromDaysLeft(c.days_left)}>{daysLeftText(c.days_left, t)}</StatusBadge>
      </header>

      <div className="grid gap-6 lg:grid-cols-2">
        <Timeline steps={steps} />
        <div className="space-y-6">
          <CaseTaskPanel c={c} onDone={onChanged} />
          <AgentPanel live={live} />
          <CaseRobotPanel c={c} version={live.robotVersion} />
        </div>
      </div>
    </div>
  );
}

const STEP_ICON: Record<TimelineStepView["state"], LucideIcon> = {
  done: Check,
  active: Loader2,
  not_started: Circle,
  skipped: SkipForward,
  upcoming: CircleDashed,
  unknown: Circle,
};

function stepCircleClass(state: TimelineStepView["state"]): string {
  switch (state) {
    case "done":
      return "bg-ok text-white";
    case "active":
      return "bg-brand text-white";
    case "skipped":
      return "bg-danger-soft text-danger-ink";
    default:
      return "border border-line bg-surface text-muted";
  }
}

function Timeline({ steps }: { steps: TimelineStepView[] }) {
  const t = useTranslate();
  return (
    <section className="rounded-xl border border-line bg-surface p-4">
      <h2 className="mb-4 flex items-center gap-2 text-base font-semibold">
        <ListChecks className="size-5 text-muted" aria-hidden />
        {t("caseDetail.timeline")}
      </h2>
      <ol>
        {steps.map((step, index) => {
          const Icon = STEP_ICON[step.state];
          const last = index === steps.length - 1;
          return (
            <li key={step.seq} className="flex gap-3">
              <div className="flex flex-col items-center">
                <span className={`flex size-7 shrink-0 items-center justify-center rounded-full ${stepCircleClass(step.state)}`}>
                  <Icon className={`size-4 ${step.state === "active" ? "animate-spin" : ""}`} aria-hidden />
                </span>
                {!last && <span className="w-px flex-1 bg-line" aria-hidden />}
              </div>
              <div className={`min-w-0 ${last ? "pb-0" : "pb-4"}`}>
                <p
                  className={`text-sm font-medium ${
                    step.state === "skipped" ? "text-muted line-through" : "text-ink"
                  }`}
                >
                  {step.name}
                </p>
                <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                  <StepTypeIcon type={step.type} className="size-3.5" />
                  <span>{t(`stepTypes.${step.type}`, step.type)}</span>
                  <span aria-hidden>•</span>
                  <span>{step.state === "unknown" ? step.rawState : t(`stepStatus.${step.state}`)}</span>
                  {step.assignee && (
                    <>
                      <span aria-hidden>•</span>
                      <span>{step.assignee}</span>
                    </>
                  )}
                </p>
                {step.at && <p className="mt-0.5 text-xs text-muted">{formatDateTime(step.at)}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
