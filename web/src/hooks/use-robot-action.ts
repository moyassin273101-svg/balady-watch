"use client";

import { useTranslate } from "@refinedev/core";
import { useState } from "react";

import { runRobotAction } from "@/lib/robot-action";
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

  const run = (call: () => Promise<RobotRunStarted | void>): Promise<void> =>
    runRobotAction(call, { setPending, setError, onDone, t: (key) => t(key) });

  return { pending, error, run };
}
