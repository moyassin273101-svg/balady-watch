"use client";

import { useEffect, useSyncExternalStore } from "react";

import { RobotConsole } from "@/lib/robot-console";
import { getConsoleConfig, openConsoleStream, reserveRun, sendConsoleHeartbeat } from "@/lib/robot-console-api";
import { INITIAL_SNAPSHOT, type ConsoleSnapshot } from "@/lib/robot-console-state";
import { checkRobotJs, startWithRobotJs, stopCurrentProcess } from "@/lib/robot-js";

/**
 * One console per tab, kept at module level: a UiPath job started here is still known (and
 * no second process starts) when the page is left and opened again.
 */
let shared: RobotConsole | null = null;

function getConsole(): RobotConsole {
  shared ??= new RobotConsole({
    getConfig: getConsoleConfig,
    reserve: reserveRun,
    heartbeat: sendConsoleHeartbeat,
    openStream: openConsoleStream,
    // stop: asked by the console only for the run it shows, whose job it still follows (stopRun).
    robot: { check: checkRobotJs, start: startWithRobotJs, stop: stopCurrentProcess },
  });
  return shared;
}

const serverSnapshot = (): ConsoleSnapshot => INITIAL_SNAPSHOT;

/** Runs the console while the page is open: it listens, reserves, starts and beats. */
export function useRobotConsole(): { state: ConsoleSnapshot; console: RobotConsole } {
  const robotConsole = getConsole();
  const state = useSyncExternalStore(robotConsole.subscribe, robotConsole.getSnapshot, serverSnapshot);
  useEffect(() => {
    robotConsole.start();
    return () => robotConsole.stop();
  }, [robotConsole]);
  return { state, console: robotConsole };
}
