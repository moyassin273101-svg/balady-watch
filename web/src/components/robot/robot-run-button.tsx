"use client";

import { useState } from "react";
import { useTranslate } from "@refinedev/core";
import { Play, AlertCircle, Info } from "lucide-react";

interface RobotRunButtonProps {
  canRunRobot: boolean;
  disabled?: boolean;
}

/**
 * "Run robot" button, enabled only when the server says the caller may run it
 * (`task.can_run_robot`). Demo only: `POST /tasks/{id}/robot-run` is not in
 * openapi.json yet, so a click shows a notice and calls no API.
 */
export function RobotRunButton({ canRunRobot, disabled = false }: RobotRunButtonProps) {
  const t = useTranslate();
  const [demo, setDemo] = useState<string | null>(null);

  const handleRun = (): void => {
    if (!canRunRobot || disabled) return;
    setDemo(t("robot.demoNotice"));
  };

  return (
    <>
      <button
        type="button"
        onClick={handleRun}
        disabled={!canRunRobot || disabled}
        title={!canRunRobot ? t("robot.notOperator") : t("robot.demoNotice")}
        className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold ${
          canRunRobot && !disabled
            ? "bg-brand text-white hover:opacity-90"
            : "bg-canvas border border-line text-muted opacity-60"
        }`}
      >
        <Play className="size-4" aria-hidden />
        {!canRunRobot ? t("robot.notOperator") : t("robot.runButton")}
        {!canRunRobot && <AlertCircle className="size-4 ms-1" aria-hidden />}
      </button>
      {demo && (
        <p className="mt-2 rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning-ink">
          <Info className="size-4 me-1" aria-hidden />
          {demo}
        </p>
      )}
    </>
  );
}
