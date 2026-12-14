"use client";

import { useState } from "react";

import { changesOf, draftIssue, draftOf, saveCaseTrigger, type TriggerDraft } from "@/lib/case-triggers";
import type { CaseTriggerOut } from "@/types";

/**
 * One row's unsaved choices. Nothing is sent before the confirmation; a refusal (the API's
 * Arabic sentence) stays next to the row with the choices as they were.
 */
export function useTriggerRow(row: CaseTriggerOut, onSaved: (next: CaseTriggerOut) => void) {
  const [draft, setDraft] = useState<TriggerDraft>(() => draftOf(row));
  const [asking, setAsking] = useState(false);
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  const issue = draftIssue(row, draft);
  const changed = changesOf(row, draft) !== null;

  const change = (next: TriggerDraft): void => {
    setDraft(next);
    setFailure(null);
  };
  const confirm = async (): Promise<void> => {
    setPending(true);
    setFailure(null);
    try {
      onSaved(await saveCaseTrigger(row, draft));
    } catch (cause) {
      setFailure(cause instanceof Error ? cause.message : String(cause));
      setAsking(false);
    } finally {
      setPending(false);
    }
  };

  return {
    draft, change, issue, changed, asking, pending, failure,
    ask: () => setAsking(true),
    closeQuestion: () => setAsking(false),
    undo: () => change(draftOf(row)),
    confirm,
  };
}

export type TriggerRowState = ReturnType<typeof useTriggerRow>;
