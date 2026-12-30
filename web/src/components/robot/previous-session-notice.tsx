"use client";

import type { ReactElement } from "react";

import { usePreviousRobotSession } from "@/hooks/use-previous-robot-session";
import { translate as t } from "@/i18n/provider";
import { dismissPreviousSession } from "@/lib/robot-previous-session";

/**
 * Shown on every page after a tab that had started a robot was closed or reloaded: the
 * robot may still be working and no tab follows it. The operator checks the robot PC or
 * cancels the run; nothing is stopped from here (lib/robot-previous-session.ts).
 * Uses the i18n `translate` directly: the app shell renders it outside the Refine context.
 */
export function PreviousSessionNotice(): ReactElement | null {
  const runs = usePreviousRobotSession();
  if (runs.length === 0) return null;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-warning-soft px-4 py-3 text-sm text-warning-ink lg:px-8"
    >
      <p className="min-w-0 flex-1">{t("robot.previousSession.notice", { runs: runs.join("، ") })}</p>
      <button
        type="button"
        onClick={dismissPreviousSession}
        className="rounded-lg border border-line bg-surface px-3 py-1.5 text-sm"
      >
        {t("robot.previousSession.dismiss")}
      </button>
    </div>
  );
}
