"use client";

import { useEffect, useSyncExternalStore } from "react";

import {
  checkPreviousSession,
  getPreviousSessionRuns,
  subscribePreviousSession,
} from "@/lib/robot-previous-session";

const NONE: readonly number[] = [];

/**
 * Runs whose robot a closed or reloaded tab of this browser may have left working
 * (lib/robot-previous-session.ts). Looked for once, when the page loads.
 */
export function usePreviousRobotSession(): readonly number[] {
  useEffect(() => {
    void checkPreviousSession();
  }, []);
  return useSyncExternalStore(subscribePreviousSession, getPreviousSessionRuns, () => NONE);
}
