/**
 * Which task an open dialog belongs to. A dialog opened for one task must not show, send or
 * be closed on behalf of another: the case page refreshes in place (live stream), so the task
 * behind a mounted action can change while its dialog is open or its request is pending.
 */
export type OpenDialog<T> = { taskId: number; value: T } | null;

/** The dialog's value while it belongs to the current task; null when closed or another's. */
export function dialogFor<T>(state: OpenDialog<T>, taskId: number): T | null {
  return state !== null && state.taskId === taskId ? state.value : null;
}

/**
 * The state kept once the task is `taskId`: another task's dialog is dropped, not hidden, so a
 * refresh that goes A → B → A does not bring A's dialog back without a new click.
 */
export function keepFor<T>(state: OpenDialog<T>, taskId: number): OpenDialog<T> {
  return state !== null && state.taskId !== taskId ? null : state;
}

/** Close only the dialog opened for `taskId`: a late answer for an older task leaves a newer dialog open. */
export function closeFor<T>(state: OpenDialog<T>, taskId: number): OpenDialog<T> {
  return state !== null && state.taskId === taskId ? null : state;
}
