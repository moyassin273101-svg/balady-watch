"use client";

import { useTranslate } from "@refinedev/core";
import { Loader2, Play } from "lucide-react";

import { useRobotAction } from "@/hooks/use-robot-action";
import { startRobotRun } from "@/lib/robot";
import type { TaskOut } from "@/types";

interface RobotRunButtonProps {
  task: TaskOut;
  /** A run of this task is already queued/ready/running (the API would answer 409). */
  busy: boolean;
  onDone: () => void;
}

/**
 * "تشغيل الروبوت": shown only when the server says the caller may run this task's robot
 * (`task.can_run_robot`, the account's robot operator). Roles are never checked here.
 */
export function RobotRunButton({ task, busy, onDone }: RobotRunButtonProps) {
  const t = useTranslate();
  const { pending, error, run } = useRobotAction(onDone);
  const taskId = task.id;
  if (!task.can_run_robot || taskId === null) return null;

  return (
    <div className="space-y-2">
      <button
        type="button"
        onClick={() => void run(() => startRobotRun(taskId))}
        disabled={pending || busy}
        className="inline-flex items-center gap-2 rounded-[10px] bg-brand px-3 py-2 text-sm font-semibold text-white hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-60"
      >
        {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Play className="size-4" aria-hidden />}
        {t("robot.runButton")}
      </button>
      {error && (
        <p role="alert" className="text-sm text-danger-ink">
          {error}
        </p>
      )}
    </div>
  );
}
