import { useState } from "react";

import { closeFor, dialogFor, type OpenDialog } from "@/lib/task-dialog";

/**
 * A dialog owned by the task it was opened for (lib/task-dialog.ts): `value` is null once the
 * task changes, and `close` (captured with the task id at render) never closes a newer task's dialog.
 */
export function useTaskDialog<T>(taskId: number) {
  const [state, setState] = useState<OpenDialog<T>>(null);
  return {
    value: dialogFor(state, taskId),
    open: (value: T) => setState({ taskId, value }),
    close: () => setState((current) => closeFor(current, taskId)),
  };
}
