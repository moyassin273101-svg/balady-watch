"use client";

import { useSyncExternalStore } from "react";

import { getRobotSession, getStopUnsureRun, subscribeRobotSession, type RobotSession } from "@/lib/robot-session";

/** The run this tab launched and keeps alive with heartbeats (null when none). */
export function useRobotSession(): RobotSession | null {
  return useSyncExternalStore(subscribeRobotSession, getRobotSession, () => null);
}

/** The run cancelled elsewhere whose robot this tab was asked to stop and could not (null: none). */
export function useRobotStopUnsure(): number | null {
  return useSyncExternalStore(subscribeRobotSession, getStopUnsureRun, () => null);
}
