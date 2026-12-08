import { useEffect, useState } from "react";

import { checkRobotJs } from "@/lib/robot-js";

/** Process names from Robot JS; skipped until `enabled` (only admins open the form). */
export function useRobotJsProcesses(enabled: boolean) {
  const [processNames, setProcessNames] = useState<string[]>([]);
  const [robotJsAvailable, setRobotJsAvailable] = useState<boolean | null>(null);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    checkRobotJs()
      .then((check) => {
        if (!cancelled) {
          setRobotJsAvailable(true);
          setProcessNames(check.names);
        }
      })
      .catch(() => {
        if (!cancelled) setRobotJsAvailable(false);
      });
    return () => {
      cancelled = true;
    };
  }, [enabled]);

  return { processNames, robotJsAvailable };
}
