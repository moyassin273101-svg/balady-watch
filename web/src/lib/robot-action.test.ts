import { beforeEach, describe, expect, it, vi } from "vitest";

const launchLib = vi.hoisted(() => ({
  cancelRunFromCard: vi.fn(),
  launchStartedRun: vi.fn(),
  launchRunFromCard: vi.fn(),
  CANCEL_STOP_UNSURE: "robot.cancelStopUnsure",
}));
vi.mock("./robot-launch", () => launchLib);

import { cancelAction, launchAction, runRobotAction } from "./robot-action";
import { runCardActions } from "./robot-cancel";
import type { RobotRunStarted } from "@/types";

/** The card around the action: its waiting state, its message, and the run the API returns. */
function card() {
  const state = { pending: false, error: null as string | null, refreshed: 0, log: [] as string[] };
  const ui = {
    setPending: (pending: boolean) => void ((state.pending = pending), state.log.push(`pending=${pending}`)),
    setError: (message: string | null) => void (state.error = message),
    onDone: () => void ((state.refreshed += 1), state.log.push("refresh")),
    t: (key: string) => `ar:${key}`,
  };
  return { state, ui };
}

beforeEach(() => void vi.clearAllMocks());

describe("the card when the cancel succeeds but the robot does not take the stop", () => {
  it("clears the waiting state, refreshes the run and shows the message", async () => {
    const { state, ui } = card();
    launchLib.cancelRunFromCard.mockResolvedValue(false); // cancelled on the platform; stop not taken
    await runRobotAction(cancelAction(7, ui.t), ui);
    expect(launchLib.cancelRunFromCard).toHaveBeenCalledWith(7);
    expect(state.log).toEqual(["pending=true", "pending=false", "refresh"]);
    expect(state.pending).toBe(false);
    expect(state.refreshed).toBe(1);
    expect(state.error).toBe("ar:robot.cancelStopUnsure");
  });

  it("keeps the message on screen once the refreshed run is cancelled and has no button", () => {
    const cancelled = { status: "cancelled", can_cancel: false } as const;
    expect(runCardActions(cancelled, true, true, "ar:robot.cancelStopUnsure")).toEqual({
      launch: false,
      cancel: false,
      visible: true,
    });
    expect(runCardActions(cancelled, true, true, null).visible).toBe(false);
  });
});

describe("the card's cancel in the other cases", () => {
  it.each([true, null])("shows no message when the stop answered %s", async (stopped) => {
    const { state, ui } = card();
    launchLib.cancelRunFromCard.mockResolvedValue(stopped);
    await runRobotAction(cancelAction(7, ui.t), ui);
    expect(state).toMatchObject({ pending: false, error: null, refreshed: 1 });
  });

  it("shows the API's message, stops waiting and refreshes when the cancel is refused", async () => {
    const { state, ui } = card();
    launchLib.cancelRunFromCard.mockRejectedValue(new Error("لا يمكن إلغاء هذا التشغيل"));
    await runRobotAction(cancelAction(7, ui.t), ui);
    expect(state).toMatchObject({ pending: false, error: "لا يمكن إلغاء هذا التشغيل", refreshed: 1 });
  });
});

describe("runRobotAction with a run to launch", () => {
  const started = { run_id: 7, status: "ready" } as RobotRunStarted;

  it("launches the returned run and shows its launch error, translated", async () => {
    const { state, ui } = card();
    launchLib.launchStartedRun.mockResolvedValue("robot.launchError.missing");
    await runRobotAction(async () => started, ui);
    expect(launchLib.launchStartedRun).toHaveBeenCalledWith(started);
    expect(state).toMatchObject({ pending: false, error: "ar:robot.launchError.missing", refreshed: 1 });
  });

  it("clears an older message when a new action starts", async () => {
    const { state, ui } = card();
    state.error = "old";
    launchLib.launchStartedRun.mockResolvedValue(null);
    await runRobotAction(async () => started, ui);
    expect(state.error).toBeNull();
  });

  it("the card's launch is one step: its error is shown and the run is not launched a second time", async () => {
    const { state, ui } = card();
    launchLib.launchRunFromCard.mockResolvedValue("robot.launchError.alreadyStarting");
    await runRobotAction(launchAction(7, ui.t), ui);
    expect(launchLib.launchRunFromCard).toHaveBeenCalledWith(7);
    expect(launchLib.launchStartedRun).not.toHaveBeenCalled();
    expect(state).toMatchObject({ pending: false, error: "ar:robot.launchError.alreadyStarting", refreshed: 1 });
    launchLib.launchRunFromCard.mockResolvedValue(null);
    await runRobotAction(launchAction(7, ui.t), ui);
    expect(state.error).toBeNull();
  });
});
