"use client";

import { useTranslate } from "@refinedev/core";
import { Cpu } from "lucide-react";

import { TONE_CLASSES } from "@/components/ui/status-badge";
import type { CaseLive } from "@/hooks/use-case-live";
import { agentToolLabel } from "@/lib/agent-steps";
import { formatDateTime } from "@/lib/datetime";
import { confidenceTone } from "@/lib/kpi";
import type { AgentDecision, AgentStepOut } from "@/types";

const DECISION_CLASSES: Record<AgentDecision, string> = {
  approved: "bg-ok-soft text-ok-ink",
  rejected: "bg-danger-soft text-danger-ink",
  retry: "bg-warning-soft text-warning-ink",
  info: "bg-brand-soft text-brand",
  handoff_human: "bg-escalated-soft text-escalated-ink",
};

/** "Agent activity": the Renewal Agent's decisions on the case, live while the case is open. */
export function AgentPanel({ live }: { live: CaseLive }) {
  const t = useTranslate();
  return (
    <section className="rounded-xl border border-line bg-surface">
      <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Cpu className="size-5 text-muted" aria-hidden />
          {t("agent.title")}
        </h2>
        <LiveBadge status={live.status} />
      </header>
      {live.error && (
        <p role="alert" className="border-b border-line px-4 py-2 text-sm text-danger-ink">
          {live.error}
        </p>
      )}
      <ul className="max-h-[28rem] divide-y divide-line overflow-y-auto">
        {live.steps.length === 0 && (
          <li className="px-4 py-6 text-center text-sm text-muted">
            {live.stepsLoading ? t("app.loading") : t("agent.waiting")}
          </li>
        )}
        {live.steps.map((step) => (
          <AgentStepRow key={step.id} step={step} />
        ))}
      </ul>
    </section>
  );
}

function LiveBadge({ status }: { status: CaseLive["status"] }) {
  const t = useTranslate();
  if (status === "live") {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ok-ink">
        <span className="size-2 animate-pulse rounded-full bg-ok" aria-hidden />
        {t("agent.live")}
      </span>
    );
  }
  if (status === "connecting" || status === "reconnecting") {
    return <span className="text-xs text-muted">{t(`agent.${status}`)}</span>;
  }
  return null;
}

function AgentStepRow({ step }: { step: AgentStepOut }) {
  const t = useTranslate();
  const tone = confidenceTone(step.confidence);
  const percent = Math.round(step.confidence * 100);
  return (
    <li className="px-4 py-3">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs text-muted" dir="ltr">
          {formatDateTime(step.at)}
        </span>
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${DECISION_CLASSES[step.decision]}`}>
          {t(`decisions.${step.decision}`, step.decision)}
        </span>
      </div>
      <p className="mt-1.5 text-sm text-ink">{step.summary}</p>
      <div className="mt-2 flex items-center justify-between gap-3">
        <span className="truncate text-xs text-muted">{agentToolLabel(step.tool, t)}</span>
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
