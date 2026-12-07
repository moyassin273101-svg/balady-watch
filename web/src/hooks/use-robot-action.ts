"use client";

import { useTranslate } from "@refinedev/core";
import { useState } from "react";

import { launchStartedRun } from "@/lib/robot-launch";
import type { RobotRunStarted } from "@/types";

interface RobotAction {
  pending: boolean;
  error: string | null;
  /** Run a robot API call; a returned run is launched (Robot JS + heartbeats). */
  run: (call: () => Promise<RobotRunStarted | void>) => Promise<void>;
}

/** Pending/error state around a robot button; `onDone` refreshes the case's runs. */
export function useRobotAction(onDone: () => void): RobotAction {
  const t = useTranslate();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (call: () => Promise<RobotRunStarted | void>): Promise<void> => {
    setPending(true);
    setError(null);
    try {
      const started = await call();
      const errorKey = started ? await launchStartedRun(started) : null;
      if (errorKey) setError(t(errorKey));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : t("app.error"));
    } finally {
      setPending(false);
      onDone();
    }
  };

  return { pending, error, run };
}
