import { useState } from "react";

import { closeFor, dialogFor, keepFor, type OpenDialog } from "@/lib/task-dialog";

/**
 * A dialog owned by the task it was opened for (lib/task-dialog.ts): `value` is null once the
 * task changes, and `close` (captured with the task id at render) never closes a newer task's dialog.
 * When the task changes the old dialog is dropped (React's "adjust state on a prop change"
 * pattern), so coming back to the first task does not reopen it.
 */
export function useTaskDialog<T>(taskId: number) {
  const [state, setState] = useState<OpenDialog<T>>(null);
  const kept = keepFor(state, taskId);
  if (kept !== state) setState(kept);
  return {
    value: dialogFor(kept, taskId),
    open: (value: T) => setState({ taskId, value }),
    close: () => setState((current) => closeFor(current, taskId)),
  };
}
