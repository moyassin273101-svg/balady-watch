import type { CaseDetail, TaskOut, TimelineStepView, TimelineUiState } from "@/types";

/** Map a contract task state to the timeline presentation state. */
export function timelineState(state: TaskOut["state"]): TimelineUiState {
  switch (state) {
    case "done":
      return "done";
    case "skipped":
    case "cancelled":
      return "skipped";
    case "upcoming":
      return "upcoming";
    case "pending":
      return "not_started";
    case "assigned":
    case "submitted":
    case "checking":
    case "rejected":
    case "escalated":
      return "active";
    default:
      // A state the web does not know yet: a neutral row labelled with the API's own value.
      return "unknown";
  }
}

/**
 * The case's timeline rows. `completedBy` is the person who finished a done step
 * (`TaskOut.completed_by`); null when a robot or the system closed it, or the step is not done.
 */
export function buildSteps(c: Pick<CaseDetail, "timeline" | "current_step">): TimelineStepView[] {
  return c.timeline.map((task) => {
    const isCurrent =
      c.current_step?.name === task.step_name &&
      task.state !== "done" &&
      task.state !== "skipped" &&
      task.state !== "upcoming";
    return {
      seq: task.seq,
      name: task.step_name,
      type: task.step_type,
      state: isCurrent ? "active" : timelineState(task.state),
      rawState: task.state,
      assignee: task.assignee?.name ?? null,
      completedBy: task.state === "done" ? (task.completed_by?.name ?? null) : null,
      at: task.completed_at,
      outcome: task.state === "done" ? (task.outcome ?? null) : null,
      waiting: task.waiting_ar ?? null,
    };
  });
}
