import { useCallback, useEffect, useRef, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { RobotDefinitionOut, RobotStepOut } from "@/types";

type LoadResult =
  | { ok: true; definitions: RobotDefinitionOut[]; steps: RobotStepOut[] }
  | { ok: false; message: string | null };

async function fetchRobotData(): Promise<LoadResult> {
  try {
    const [defsRes, stepsRes] = await Promise.all([
      apiFetch<RobotDefinitionOut[]>("/admin/robot-definitions"),
      apiFetch<RobotStepOut[]>("/admin/robot-steps"),
    ]);
    return { ok: true, definitions: defsRes.data, steps: stepsRes.data };
  } catch (cause) {
    return { ok: false, message: cause instanceof Error && cause.message ? cause.message : null };
  }
}

/**
 * Robot definitions and robot steps for the admin page. Nothing is fetched until `enabled`
 * (the user holds `robots:manage`), so other users never trigger 403 calls. Only the latest
 * request may write state, so overlapping reloads cannot race.
 */
export function useRobotDefinitions(enabled: boolean, loadFailed: string) {
  const [definitions, setDefinitions] = useState<RobotDefinitionOut[]>([]);
  const [steps, setSteps] = useState<RobotStepOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);

  /** Start a request; its result is applied only while it is still the latest one. */
  const start = useCallback((): void => {
    const id = ++requestId.current;
    void fetchRobotData().then((result) => {
      if (id !== requestId.current) return;
      if (result.ok) {
        setDefinitions(result.definitions);
        setSteps(result.steps);
        setError(null);
      } else {
        setError(result.message ?? loadFailed);
      }
      setLoading(false);
    });
  }, [loadFailed]);

  useEffect(() => {
    if (!enabled) return;
    start();
    return () => {
      // Invalidate the in-flight request on unmount or when access is lost.
      requestId.current += 1;
    };
  }, [enabled, start]);

  const reload = useCallback((): void => {
    setLoading(true);
    start();
  }, [start]);

  return { definitions, steps, loading, error, reload, setDefinitions };
}
