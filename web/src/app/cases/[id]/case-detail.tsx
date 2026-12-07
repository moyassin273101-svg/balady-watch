"use client";

import { useTranslate } from "@refinedev/core";
import {
  Bot,
  Check,
  Circle,
  CircleDashed,
  Cpu,
  ListChecks,
  Loader2,
  Monitor,
  SkipForward,
  X,
  type LucideIcon,
} from "lucide-react";

import { StatusBadge, TONE_CLASSES } from "@/components/ui/status-badge";
import { StepTypeIcon } from "@/components/ui/step-type-icon";
import { useAgentEventStream } from "@/hooks/use-agent-event-stream";
import { formatDateTime } from "@/lib/format";
import { confidenceTone } from "@/lib/kpi";
import { toneFromDaysLeft } from "@/lib/status";
import { daysLeftText } from "@/lib/time-text";
import { buildRobotRuns } from "@/mocks/case-detail";
import type {
  AgentDecision,
  CaseDetail as CaseDetailData,
  CaseEvent,
  RobotRun,
  RobotStepStatus,
  StepType,
  TaskOut,
  TimelineStepView,
  TimelineUiState,
} from "@/types";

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
    default:
      return "active";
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
      type: task.step_type as StepType,
      state: isCurrent ? "active" : timelineState(task.state),
      assignee: task.assignee?.name ?? null,
      at: task.completed_at,
    };
  });
}

export function CaseDetail({ c }: { c: CaseDetailData }) {
  const t = useTranslate();
  const steps = buildSteps(c);
  const runs = buildRobotRuns(c);
  const { events, live } = useAgentEventStream(c);

  return (
    <div className="mt-2">
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold">{t(`assetKinds.${c.asset_kind}`, c.asset_kind)}</h1>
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
        </div>
        <StatusBadge tone={toneFromDaysLeft(c.days_left)}>{daysLeftText(c.days_left, t)}</StatusBadge>
      </header>

      <div className="grid gap-6 lg:grid-cols-2">
        <Timeline steps={steps} />
        <div className="space-y-6">
          <AgentPanel events={events} live={live} />
          {runs.map((run) => (
            <RobotPanel key={run.id} run={run} />
          ))}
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
                  <span>{t(`stepTypes.${step.type}`)}</span>
                  <span aria-hidden>•</span>
                  <span>{t(`stepStatus.${step.state}`)}</span>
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

function AgentPanel({ events, live }: { events: CaseEvent[]; live: boolean }) {
  const t = useTranslate();
  return (
    <section className="rounded-xl border border-line bg-surface">
      <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Cpu className="size-5 text-muted" aria-hidden />
          {t("agent.title")}
          <span className="rounded-full bg-warning-soft px-2 py-0.5 text-[10px] font-medium text-warning-ink">
            {t("caseDetail.demoBadge")}
          </span>
        </h2>
        {live && (
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ok-ink">
            <span className="size-2 animate-pulse rounded-full bg-ok" aria-hidden />
            {t("agent.live")}
          </span>
        )}
      </header>
      <ul className="max-h-[28rem] divide-y divide-line overflow-y-auto">
        {events.length === 0 && <li className="px-4 py-6 text-center text-sm text-muted">{t("agent.waiting")}</li>}
        {events.map((event) => (
          <AgentEventRow key={event.id} event={event} />
        ))}
      </ul>
    </section>
  );
}

const DECISION_CLASSES: Record<AgentDecision, string> = {
  approved: "bg-ok-soft text-ok-ink",
  rejected: "bg-danger-soft text-danger-ink",
  retry: "bg-warning-soft text-warning-ink",
  info: "bg-brand-soft text-brand",
  handoff_human: "bg-escalated-soft text-escalated-ink",
};

function AgentEventRow({ event }: { event: CaseEvent }) {
  const t = useTranslate();
  const tone = confidenceTone(event.confidence);
  const percent = Math.round(event.confidence * 100);
  return (
    <li className="px-4 py-3">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs text-muted" dir="ltr">
          {formatDateTime(event.at)}
        </span>
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${DECISION_CLASSES[event.decision]}`}>
          {t(`decisions.${event.decision}`, event.decision)}
        </span>
      </div>
      <p className="mt-1.5 text-sm text-ink">{event.summary}</p>
      <div className="mt-2 flex items-center justify-between gap-3">
        <span className="truncate text-xs text-muted">{event.tool}</span>
        <div className="flex shrink-0 items-center gap-2">
          <span className="sr-only">{t("agent.confidence")}</span>
          <div className="h-1.5 w-24 overflow-hidden rounded-full bg-line" aria-hidden>
            <div className={`h-full rounded-full ${TONE_CLASSES[tone].dot}`} style={{ width: `${percent}%` }} />
          </div>
          <span className="w-8 text-end text-xs tabular-nums text-muted">{percent}%</span>
        </div>
      </div>
    </li>
  );
}

const ROBOT_STEP_ICON: Record<RobotStepStatus, LucideIcon> = {
  success: Check,
  running: Loader2,
  failed: X,
  queued: Circle,
};

const ROBOT_STEP_CLASS: Record<RobotStepStatus, string> = {
  success: "text-ok",
  running: "text-brand",
  failed: "text-danger",
  queued: "text-muted",
};

function RobotPanel({ run }: { run: RobotRun }) {
  const t = useTranslate();
  const screenshots = run.steps.filter((step) => step.screenshot);
  return (
    <section className="rounded-xl border border-line bg-surface">
      <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Bot className="size-5 text-muted" aria-hidden />
          {t("robot.title")}
          <span className="rounded-full bg-warning-soft px-2 py-0.5 text-[10px] font-medium text-warning-ink">
            {t("caseDetail.demoBadge")}
          </span>
        </h2>
        <span className="text-xs text-muted" dir="ltr">
          {run.robot}
        </span>
      </header>
      <div className="space-y-4 p-4">
        <div>
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-xs font-semibold text-muted">{t("robot.steps")}</h3>
            <span className="text-xs text-muted">{t(`robot.runStatus.${run.status}`)}</span>
          </div>
          <ul className="space-y-1.5">
            {run.steps.map((step) => {
              const Icon = ROBOT_STEP_ICON[step.status];
              return (
                <li key={step.seq} className="flex items-center gap-2 text-sm">
                  <Icon
                    className={`size-4 shrink-0 ${ROBOT_STEP_CLASS[step.status]} ${
                      step.status === "running" ? "animate-spin" : ""
                    }`}
                    aria-hidden
                  />
                  <span className="min-w-0 flex-1 truncate">{step.name}</span>
                  <span className="text-xs text-muted">{t(`robot.stepStatus.${step.status}`)}</span>
                </li>
              );
            })}
          </ul>
        </div>

        <div>
          <h3 className="mb-2 text-xs font-semibold text-muted">{t("robot.screenshots")}</h3>
          {screenshots.length === 0 ? (
            <p className="text-sm text-muted">{t("robot.noScreenshots")}</p>
          ) : (
            <div className="grid grid-cols-3 gap-2">
              {screenshots.map((step) => (
                <figure key={step.seq} className="overflow-hidden rounded-lg border border-line">
                  <div className="flex aspect-video items-center justify-center bg-gradient-to-br from-line to-canvas">
                    <Monitor className="size-5 text-muted" aria-hidden />
                  </div>
                  <figcaption className="truncate px-1.5 py-1 text-[10px] text-muted" dir="ltr" title={step.screenshot ?? ""}>
                    {step.screenshot}
                  </figcaption>
                </figure>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
