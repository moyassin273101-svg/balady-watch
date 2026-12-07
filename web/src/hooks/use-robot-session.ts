"use client";

import { useSyncExternalStore } from "react";

import { getRobotSession, subscribeRobotSession, type RobotSession } from "@/lib/robot-session";

/** The run this tab launched and keeps alive with heartbeats (null when none). */
export function useRobotSession(): RobotSession | null {
  return useSyncExternalStore(subscribeRobotSession, getRobotSession, () => null);
}
