import { useCallback, useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { RobotDefinitionOut, RobotStepOut } from "@/types";

export function useRobotDefinitions() {
  const [definitions, setDefinitions] = useState<RobotDefinitionOut[]>([]);
  const [steps, setSteps] = useState<RobotStepOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = (): (() => void) => {
    let cancelled = false;
    (async () => {
      try {
        const [defsRes, stepsRes] = await Promise.all([
          apiFetch<RobotDefinitionOut[]>("/admin/robot-definitions"),
          apiFetch<RobotStepOut[]>("/admin/robot-steps"),
        ]);
        if (!cancelled) {
          setDefinitions(defsRes.data);
          setSteps(stepsRes.data);
          setError(null);
        }
      } catch (cause) {
        if (!cancelled) {
          setError(cause instanceof Error ? cause.message : "حدث خطأ أثناء تحميل البيانات.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  };

  useEffect(() => {
    const cleanup = load();
    return cleanup;
  }, []);

  const reload = useCallback(() => {
    void load();
  }, []);

  return { definitions, steps, loading, error, reload, setDefinitions };
}
