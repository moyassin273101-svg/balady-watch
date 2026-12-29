"use client";

import { useTranslate } from "@refinedev/core";
import { Check, Circle, Loader2, X, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { useRobotAction } from "@/hooks/use-robot-action";
import { useRobotStopUnsure } from "@/hooks/use-robot-session";
import { formatDateTime } from "@/lib/datetime";
import { robotStepLabel } from "@/lib/robot";
import { cancelGateStep, runCardActions, type CancelGate, type CancelGateEvent } from "@/lib/robot-cancel";
import { cancelAction, launchAction } from "@/lib/robot-action";
import type { RobotRunDetail, RobotRunStepOut } from "@/types";

import { CancelRunDialog } from "./cancel-run-dialog";

const STEP_ICON: Record<RobotRunStepOut["status"], LucideIcon> = {
  success: Check,
  running: Loader2,
  failed: X,
  queued: Circle,
};

const STEP_CLASS: Record<RobotRunStepOut["status"], string> = {
  success: "text-ok",
  running: "text-brand animate-spin",
  failed: "text-danger",
  queued: "text-muted",
};

interface RobotRunCardProps {
  run: RobotRunDetail;
  /** The caller may launch this run (its task's `can_run_robot`). Cancel: the run's own `can_cancel`. */
  canRun: boolean;
  /** This tab launched the run and is sending its heartbeats. */
  launchedHere: boolean;
  onChange: () => void;
}

export function RobotRunCard({ run, canRun, launchedHere, onChange }: RobotRunCardProps) {
  const t = useTranslate();
  // Cancelled from another browser, and the robot this tab started did not take the stop.
  const stopUnsure = useRobotStopUnsure() === run.id;
  return (
    <article className="space-y-3 rounded-lg border border-line p-3">
      <header className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="font-medium">{run.robot.display_name_ar}</span>
        <span className="text-xs text-muted">
          {t(`robot.runStatus.${run.status}`, run.status)}
          {run.queue_position !== null && ` • ${t("robot.queuePosition", { position: run.queue_position })}`}
        </span>
      </header>
      {run.error && (
        <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
          {run.error}
          {run.error_code && <span className="ms-1 font-mono text-xs" dir="ltr">({run.error_code})</span>}
        </p>
      )}
      {launchedHere && <p className="text-xs text-warning-ink">{t("robot.launchedHere")}</p>}
      {stopUnsure && (
        <p role="alert" className="text-sm text-danger-ink">
          {t("robot.cancelStopUnsure")}
        </p>
      )}
      <RobotRunSteps steps={run.steps} />
      <RobotRunActions run={run} canRun={canRun} launchedHere={launchedHere} onChange={onChange} />
    </article>
  );
}

function RobotRunSteps({ steps }: { steps: RobotRunStepOut[] }) {
  const t = useTranslate();
  if (steps.length === 0) return <p className="text-sm text-muted">{t("robot.noSteps")}</p>;
  return (
    <ul className="space-y-2">
      {steps.map((step) => {
        // A step status the web does not know yet: a neutral icon, the API's value as its label.
        const known = Object.hasOwn(STEP_ICON, step.status);
        const Icon = known ? STEP_ICON[step.status] : Circle;
        const label = robotStepLabel(step);
        return (
          <li key={`${step.seq}-${step.status}`} className="text-sm">
            <div className="flex items-center gap-2">
              <Icon className={`size-4 shrink-0 ${known ? STEP_CLASS[step.status] : "text-muted"}`} aria-hidden />
              <span className="min-w-0 flex-1 truncate">{label}</span>
              <span className="text-xs text-muted" title={formatDateTime(step.at)}>
                {t(`robot.stepStatus.${step.status}`, step.status)}
              </span>
            </div>
            {step.message && <p className="ms-6 text-xs text-muted">{step.message}</p>}
            {step.screenshot_url && (
              <a href={step.screenshot_url} target="_blank" rel="noreferrer" className="ms-6 mt-1 block w-40">
                {/* Pre-signed S3 URL on a host next/image does not know; it expires in 15 minutes. */}
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={step.screenshot_url} alt={label} loading="lazy" className="rounded border border-line" />
              </a>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function RobotRunActions({ run, canRun, launchedHere, onChange }: RobotRunCardProps) {
  const t = useTranslate();
  const { pending, error, run: act } = useRobotAction(onChange);
  const { launch: canLaunch, cancel: canCancel, visible } = runCardActions(run, canRun, launchedHere, error);
  const [gate, setGate] = useState<CancelGate>("closed");
  // «إلغاء التشغيل» only asks: the dialog's confirm is what cancels (lib/robot-cancel.ts).
  const onGate = (event: CancelGateEvent): void => {
    const step = cancelGateStep(gate, event);
    setGate(step.gate);
    if (step.cancel) void act(cancelAction(run.id, (key) => t(key)));
  };
  if (!visible) return null;

  return (
    <div className="flex flex-wrap items-center gap-2">
      {canLaunch && (
        <button
          type="button"
          disabled={pending}
          onClick={() => void act(launchAction(run.id, (key) => t(key)))}
          className="rounded-[10px] bg-brand px-3 py-1.5 text-sm font-semibold text-white hover:bg-brand-dark disabled:opacity-60"
        >
          {t("robot.launchHere")}
        </button>
      )}
      {canCancel && (
        <button
          type="button"
          disabled={pending}
          onClick={() => onGate("ask")}
          className="rounded-lg border border-line px-3 py-1.5 text-sm disabled:opacity-60"
        >
          {t("robot.cancel")}
        </button>
      )}
      {canCancel && gate === "asking" && (
        <CancelRunDialog
          name={run.robot.display_name_ar}
          onConfirm={() => onGate("confirm")}
          onClose={() => onGate("back")}
        />
      )}
      {error && (
        <p role="alert" className="w-full text-sm text-danger-ink">
          {error}
        </p>
      )}
    </div>
  );
}
