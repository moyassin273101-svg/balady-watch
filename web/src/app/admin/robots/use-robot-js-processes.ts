import { useEffect, useState } from "react";

import { checkRobotJs } from "@/lib/robot-js";

export function useRobotJsProcesses() {
  const [processNames, setProcessNames] = useState<string[]>([]);
  const [robotJsAvailable, setRobotJsAvailable] = useState<boolean | null>(null);

  useEffect(() => {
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
  }, []);

  return { processNames, robotJsAvailable };
}
