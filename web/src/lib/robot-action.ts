import { cancelRunFromCard, CANCEL_STOP_UNSURE, launchRunFromCard, launchStartedRun } from "./robot-launch";
import type { RobotRunStarted } from "@/types";

/** What a robot button shows while and after its action (hooks/use-robot-action.ts keeps it). */
export interface RobotActionUi {
  setPending: (pending: boolean) => void;
  setError: (message: string | null) => void;
  /** Refresh the case's runs. */
  onDone: () => void;
  t: (key: string) => string;
}

/**
 * Run a robot API call for a button; a returned run is launched (Robot JS + heartbeats).
 * Whatever happens, the waiting state is cleared and the runs are refreshed: a failure
 * after the call went through (a launch, a stop) still shows what the platform now says.
 */
export async function runRobotAction(call: () => Promise<RobotRunStarted | void>, ui: RobotActionUi): Promise<void> {
  ui.setPending(true);
  ui.setError(null);
  try {
    const started = await call();
    const errorKey = started ? await launchStartedRun(started) : null;
    if (errorKey) ui.setError(ui.t(errorKey));
  } catch (cause) {
    ui.setError(cause instanceof Error ? cause.message : ui.t("app.error"));
  } finally {
    ui.setPending(false);
    ui.onDone();
  }
}

/**
 * The card's «تشغيل على جهازي» as a button action: the launch request and the start are one
 * step (lib/robot-launch.ts), so a run already being launched here is asked for nothing.
 */
export function launchAction(runId: number, t: (key: string) => string): () => Promise<void> {
  return async () => {
    const errorKey = await launchRunFromCard(runId);
    if (errorKey) throw new Error(t(errorKey));
  };
}

/**
 * The card's cancel as a button action: the cancel went through, but the robot this tab
 * started did not take the stop → the card says so (the run is refreshed as cancelled).
 */
export function cancelAction(runId: number, t: (key: string) => string): () => Promise<void> {
  return async () => {
    if ((await cancelRunFromCard(runId)) === false) throw new Error(t(CANCEL_STOP_UNSURE));
  };
}
