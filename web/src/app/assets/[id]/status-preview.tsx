"use client";

import { useTranslate } from "@refinedev/core";
import { BadgeCheck, Bot, ScanSearch, UserRound, type LucideIcon } from "lucide-react";

import { Notice } from "@/components/ui/form-bits";
import { useLoad } from "@/hooks/use-load";
import type { ManualStatus } from "@/lib/asset-status";
import { loadStatusPreview, previewView } from "@/lib/status-preview";
import type { PlannedStep } from "@/types";

const STEP_ICONS: Record<PlannedStep["type"], LucideIcon> = { robot: Bot, human: UserRound, approval: BadgeCheck, agent_check: ScanSearch };

function StepLine({ step }: { step: PlannedStep }) {
  const t = useTranslate();
  const Icon = STEP_ICONS[step.type] ?? UserRound;
  return (
    <li className="flex items-start gap-2">
      <Icon className="mt-0.5 size-4 shrink-0 text-muted" aria-label={t(`assetStatus.preview.stepTypes.${step.type}`, step.type)} />
      <div>
        <span>{step.label}</span>
        {step.robot_name && <span className="ms-2 text-xs text-muted">{t("assetStatus.preview.robot", { name: step.robot_name })}</span>}
        {step.human_fallback && <span className="block text-xs text-warning-ink">{t("assetStatus.preview.humanFallback")}</span>}
      </div>
    </li>
  );
}

/** What saving the chosen status would do (information only: the save button never waits for it). */
export function StatusPreviewPanel({ assetId, current, chosen }: { assetId: number; current: string; chosen: ManualStatus }) {
  const t = useTranslate();
  const preview = useLoad(() => loadStatusPreview(assetId, chosen), `${assetId}|${chosen}`);
  if (preview.loading) return <p className="text-sm text-muted" role="status">{t("assetStatus.preview.loading")}</p>;
  if (preview.error || !preview.data) {
    return <Notice tone="warning">{t("assetStatus.preview.failed", { message: preview.error?.message ?? t("app.error") })}</Notice>;
  }
  const view = previewView(preview.data, current, chosen);
  return (
    <div className="space-y-2 rounded-lg border border-line bg-canvas p-3 text-sm" aria-live="polite">
      <h3 className="text-xs font-semibold text-muted">{t("assetStatus.preview.title")}</h3>
      {view.opens !== null && <p className="font-medium">{t("assetStatus.preview.opensCase", { template: view.opens })}</p>}
      {view.steps.length > 0 && <ol className="space-y-1.5">{view.steps.map((step) => <StepLine key={step.seq} step={step} />)}</ol>}
      {view.running && <p><span className="font-medium">{t("assetStatus.preview.runningCase")}: </span>{view.running}</p>}
      {view.note && <p className="text-muted">{view.note}</p>}
    </div>
  );
}
