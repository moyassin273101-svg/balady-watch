import { describe, expect, it } from "vitest";

import { closeFor, dialogFor, keepFor, type OpenDialog } from "./task-dialog";

describe("a dialog belongs to the task it was opened for", () => {
  const openForA: OpenDialog<"cancel"> = { taskId: 1, value: "cancel" };

  it("shows while its task is the current one", () => {
    expect(dialogFor(openForA, 1)).toBe("cancel");
  });

  it("hides when a refresh brings another task, so nothing typed for A goes to B", () => {
    expect(dialogFor(openForA, 2)).toBeNull();
    expect(dialogFor(null, 1)).toBeNull();
  });

  it("closes for its own task", () => {
    expect(closeFor(openForA, 1)).toBeNull();
  });

  it("a late answer for task A leaves the dialog opened for task B open", () => {
    const openForB: OpenDialog<true> = { taskId: 2, value: true };
    expect(closeFor(openForB, 1)).toBe(openForB);
    expect(closeFor(null, 1)).toBeNull();
  });

  it("is dropped when the task changes, so A → B → A does not reopen A's dialog", () => {
    // The hook's renders: task 1 with its dialog open, then task 2, then task 1 again.
    let state: OpenDialog<"cancel"> = openForA;
    state = keepFor(state, 1);
    expect(dialogFor(state, 1)).toBe("cancel");
    state = keepFor(state, 2);
    expect(state).toBeNull();
    state = keepFor(state, 1);
    expect(dialogFor(state, 1)).toBeNull();
  });

  it("keeps the same state object while the task stays (no extra render)", () => {
    expect(keepFor(openForA, 1)).toBe(openForA);
    expect(keepFor(null, 1)).toBeNull();
  });
});
